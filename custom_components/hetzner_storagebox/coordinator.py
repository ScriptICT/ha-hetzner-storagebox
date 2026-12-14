"""Data coordinator: polls the API, tracks history and raises notifications."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
import time
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import HetznerApiError, HetznerAuthError, HetznerStorageBoxApi
from .const import (
    CONF_CRITICAL_THRESHOLD,
    CONF_DAYS_WARNING,
    CONF_NOTIFY,
    CONF_SCAN_INTERVAL,
    CONF_SNAPSHOT_THRESHOLD,
    CONF_THRESHOLD,
    DEFAULT_CRITICAL_THRESHOLD,
    DEFAULT_DAYS_WARNING,
    DEFAULT_NOTIFY,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SNAPSHOT_THRESHOLD,
    DEFAULT_THRESHOLD,
    DOMAIN,
    EVENT_ALERT,
    EVENT_THRESHOLD_REACHED,
    HISTORY_DAYS,
    SAMPLE_INTERVAL,
    STORAGE_VERSION,
)
from .growth import add_sample, growth_per_day

_LOGGER = logging.getLogger(__name__)

type HetznerStorageBoxConfigEntry = ConfigEntry[StorageBoxCoordinator]


@dataclass(frozen=True)
class StorageBox:
    """Snapshot of one storage box plus derived values."""

    id: int
    name: str
    raw: dict[str, Any]
    used: int | None
    used_data: int | None
    used_snapshots: int | None
    capacity: int | None
    growth_24h: float | None
    growth_7d: float | None
    fetched_at: float = 0.0

    @property
    def free(self) -> int | None:
        if self.used is None or self.capacity is None:
            return None
        return max(self.capacity - self.used, 0)

    @property
    def usage_percent(self) -> float | None:
        if self.used is None or not self.capacity:
            return None
        return self.used / self.capacity * 100

    @property
    def days_until_full(self) -> float | None:
        """Estimate based on 7d growth (falls back to 24h). None if not growing."""
        rate = self.growth_7d if self.growth_7d is not None else self.growth_24h
        free = self.free
        if rate is None or rate <= 0 or free is None:
            return None
        return free / rate

    @property
    def snapshot_percent(self) -> float | None:
        """Share of the used space that is taken by snapshots."""
        if self.used_snapshots is None or not self.used:
            return None
        return self.used_snapshots / self.used * 100

    @property
    def full_date(self) -> datetime | None:
        """Expected moment the box is full, based on `days_until_full`."""
        days = self.days_until_full
        if days is None or not self.fetched_at:
            return None
        return datetime.fromtimestamp(self.fetched_at, timezone.utc) + timedelta(days=days)


@dataclass(frozen=True)
class AlertKind:
    """One kind of alert: how it is raised, cleared and presented."""

    kind: str
    severity: ir.IssueSeverity


ALERT_KINDS = (
    AlertKind("usage_warning", ir.IssueSeverity.WARNING),
    AlertKind("usage_critical", ir.IssueSeverity.CRITICAL),
    AlertKind("days_until_full", ir.IssueSeverity.WARNING),
    AlertKind("snapshots_large", ir.IssueSeverity.WARNING),
)


class StorageBoxCoordinator(DataUpdateCoordinator[dict[int, StorageBox]]):
    """Fetch all storage boxes of the project in one call."""

    config_entry: HetznerStorageBoxConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: HetznerStorageBoxConfigEntry,
        api: HetznerStorageBoxApi,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                minutes=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.api = api
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._history: dict[str, list[list[float]]] = {}
        self._alerted: set[tuple[int, str]] = set()

    @property
    def threshold(self) -> float:
        return self.config_entry.options.get(CONF_THRESHOLD, DEFAULT_THRESHOLD)

    @property
    def critical_threshold(self) -> float:
        return self.config_entry.options.get(CONF_CRITICAL_THRESHOLD, DEFAULT_CRITICAL_THRESHOLD)

    @property
    def days_warning(self) -> float:
        return self.config_entry.options.get(CONF_DAYS_WARNING, DEFAULT_DAYS_WARNING)

    @property
    def snapshot_threshold(self) -> float:
        return self.config_entry.options.get(CONF_SNAPSHOT_THRESHOLD, DEFAULT_SNAPSHOT_THRESHOLD)

    async def async_load_history(self) -> None:
        data = await self._store.async_load()
        self._history = (data or {}).get("history", {})

    async def _async_update_data(self) -> dict[int, StorageBox]:
        try:
            raw_boxes = await self.api.list_storage_boxes()
        except HetznerAuthError as err:
            raise ConfigEntryAuthFailed("Hetzner API token rejected") from err
        except HetznerApiError as err:
            raise UpdateFailed(f"Error talking to Hetzner API: {err}") from err

        now = time.time()
        result: dict[int, StorageBox] = {}
        for raw in raw_boxes:
            box_id = raw["id"]
            stats = raw.get("stats") or {}
            used = stats.get("size")
            samples = self._history.setdefault(str(box_id), [])
            g24 = g7 = None
            if used is not None:
                add_sample(samples, now, used, SAMPLE_INTERVAL, HISTORY_DAYS)
                g24 = growth_per_day(samples, now, used, 1)
                g7 = growth_per_day(samples, now, used, 7)
            result[box_id] = StorageBox(
                id=box_id,
                name=raw.get("name") or raw.get("username") or f"Storage Box {box_id}",
                raw=raw,
                used=used,
                used_data=stats.get("size_data"),
                used_snapshots=stats.get("size_snapshots"),
                capacity=(raw.get("storage_box_type") or {}).get("size"),
                growth_24h=g24,
                growth_7d=g7,
                fetched_at=now,
            )

        # Forget history of boxes that no longer exist.
        for key in list(self._history):
            if int(key) not in result:
                del self._history[key]
        self._store.async_delay_save(lambda: {"history": self._history}, 60)

        self._check_thresholds(result)
        return result

    def _conditions(self, box: StorageBox) -> dict[str, tuple[bool, bool]]:
        """Per alert kind: (should be raised, may be cleared). The gap is hysteresis."""
        pct = box.usage_percent
        days = box.days_until_full
        snap = box.snapshot_percent
        warn, crit = self.threshold, self.critical_threshold
        days_limit, snap_limit = self.days_warning, self.snapshot_threshold
        return {
            "usage_warning": (
                pct is not None and pct >= warn,
                pct is None or pct < warn - 1,
            ),
            "usage_critical": (
                pct is not None and pct >= crit,
                pct is None or pct < crit - 1,
            ),
            "days_until_full": (
                days_limit > 0 and days is not None and days <= days_limit,
                days_limit <= 0 or days is None or days > days_limit + 1,
            ),
            "snapshots_large": (
                snap_limit > 0 and snap is not None and snap >= snap_limit,
                snap_limit <= 0 or snap is None or snap < snap_limit - 1,
            ),
        }

    def _check_thresholds(self, boxes: dict[int, StorageBox]) -> None:
        for box in boxes.values():
            conditions = self._conditions(box)
            for alert in ALERT_KINDS:
                trigger, clear = conditions[alert.kind]
                key = (box.id, alert.kind)
                if key not in self._alerted and trigger:
                    self._alerted.add(key)
                    self._raise(box, alert)
                elif key in self._alerted and clear:
                    self._alerted.discard(key)
                    self._clear(box, alert)
                elif key not in self._alerted and not trigger:
                    # Drop issues left over from before a restart or an options change.
                    self._clear(box, alert)

    def _payload(self, box: StorageBox, alert: AlertKind) -> dict[str, Any]:
        thresholds = {
            "usage_warning": self.threshold,
            "usage_critical": self.critical_threshold,
            "days_until_full": self.days_warning,
            "snapshots_large": self.snapshot_threshold,
        }
        data: dict[str, Any] = {
            "storage_box_id": box.id,
            "name": box.name,
            "usage_percent": round(box.usage_percent or 0, 1),
            "threshold": thresholds[alert.kind],
        }
        if alert.kind != "usage_warning":
            data["kind"] = alert.kind
            data["days_until_full"] = (
                None if box.days_until_full is None else round(box.days_until_full, 1)
            )
            data["snapshot_percent"] = (
                None if box.snapshot_percent is None else round(box.snapshot_percent, 1)
            )
        return data

    def _raise(self, box: StorageBox, alert: AlertKind) -> None:
        payload = self._payload(box, alert)
        self.hass.bus.async_fire(
            EVENT_THRESHOLD_REACHED if alert.kind == "usage_warning" else EVENT_ALERT,
            payload,
        )
        if not self.config_entry.options.get(CONF_NOTIFY, DEFAULT_NOTIFY):
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            f"{box.id}_{alert.kind}",
            is_fixable=False,
            severity=alert.severity,
            translation_key=alert.kind,
            translation_placeholders={
                "name": box.name,
                "usage": f"{box.usage_percent or 0:.1f}",
                "threshold": f"{payload['threshold']:.0f}",
                "free": _gib(box.free or 0),
                "days": "?" if box.days_until_full is None else f"{box.days_until_full:.0f}",
                "snapshots": "?" if box.snapshot_percent is None else f"{box.snapshot_percent:.0f}",
            },
        )

    def _clear(self, box: StorageBox, alert: AlertKind) -> None:
        ir.async_delete_issue(self.hass, DOMAIN, f"{box.id}_{alert.kind}")
        if alert.kind == "usage_warning":
            # Notification id used by 0.2 and earlier.
            persistent_notification.async_dismiss(self.hass, f"{DOMAIN}_{box.id}_near_full")


def _gib(value: float) -> str:
    return f"{value / 1024**3:,.1f} GiB"
