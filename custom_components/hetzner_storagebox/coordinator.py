"""Data coordinator: polls the API, tracks history and raises notifications."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import logging
import time
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import HetznerApiError, HetznerAuthError, HetznerStorageBoxApi
from .const import (
    CONF_NOTIFY,
    CONF_SCAN_INTERVAL,
    CONF_THRESHOLD,
    DEFAULT_NOTIFY,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_THRESHOLD,
    DOMAIN,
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
        self._alerted: set[int] = set()

    @property
    def threshold(self) -> float:
        return self.config_entry.options.get(CONF_THRESHOLD, DEFAULT_THRESHOLD)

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
            )

        # Forget history of boxes that no longer exist.
        for key in list(self._history):
            if int(key) not in result:
                del self._history[key]
        self._store.async_delay_save(lambda: {"history": self._history}, 60)

        self._check_thresholds(result)
        return result

    def _check_thresholds(self, boxes: dict[int, StorageBox]) -> None:
        notify = self.config_entry.options.get(CONF_NOTIFY, DEFAULT_NOTIFY)
        threshold = self.threshold
        for box in boxes.values():
            pct = box.usage_percent
            if pct is None:
                continue
            notification_id = f"{DOMAIN}_{box.id}_near_full"
            if pct >= threshold and box.id not in self._alerted:
                self._alerted.add(box.id)
                self.hass.bus.async_fire(
                    EVENT_THRESHOLD_REACHED,
                    {
                        "storage_box_id": box.id,
                        "name": box.name,
                        "usage_percent": round(pct, 1),
                        "threshold": threshold,
                    },
                )
                if notify:
                    persistent_notification.async_create(
                        self.hass,
                        _notification_message(box, threshold),
                        title=f"Storage Box {box.name} almost full",
                        notification_id=notification_id,
                    )
            # Small hysteresis so we don't flap around the threshold.
            elif pct < threshold - 1 and box.id in self._alerted:
                self._alerted.discard(box.id)
                persistent_notification.async_dismiss(self.hass, notification_id)


def _gib(value: float) -> str:
    return f"{value / 1024**3:,.1f} GiB"


def _notification_message(box: StorageBox, threshold: float) -> str:
    lines = [
        f"**{box.name}** uses {box.usage_percent:.1f}% "
        f"({_gib(box.used or 0)} of {_gib(box.capacity or 0)}), "
        f"threshold is {threshold:.0f}%.",
        f"Free: {_gib(box.free or 0)}.",
    ]
    if box.days_until_full is not None:
        lines.append(f"At the current growth rate the box will be full in ~{box.days_until_full:.0f} days.")
    return "\n\n".join(lines)
