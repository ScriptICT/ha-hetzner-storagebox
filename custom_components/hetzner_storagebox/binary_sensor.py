"""Problem and access binary sensors per storage box."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HetznerStorageBoxConfigEntry, StorageBox, StorageBoxCoordinator
from .entity import StorageBoxEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class StorageBoxBinarySensorDescription(BinarySensorEntityDescription):
    value_fn: Callable[[StorageBox, StorageBoxCoordinator], bool | None]
    attrs_fn: Callable[[StorageBox, StorageBoxCoordinator], dict[str, Any]] | None = None


def _at_least(value: float | None, limit: float) -> bool | None:
    return None if value is None else value >= limit


def _access(key: str) -> StorageBoxBinarySensorDescription:
    """Access settings (SSH, WebDAV, ...) as reported by the API."""
    return StorageBoxBinarySensorDescription(
        key=f"access_{key}",
        translation_key=f"access_{key}",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda b, _c: (b.raw.get("access_settings") or {}).get(key),
    )


BINARY_SENSORS: tuple[StorageBoxBinarySensorDescription, ...] = (
    StorageBoxBinarySensorDescription(
        key="near_full",
        translation_key="near_full",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda b, c: _at_least(b.usage_percent, c.threshold),
        attrs_fn=lambda b, c: {"threshold": c.threshold},
    ),
    StorageBoxBinarySensorDescription(
        key="critically_full",
        translation_key="critically_full",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda b, c: _at_least(b.usage_percent, c.critical_threshold),
        attrs_fn=lambda b, c: {"threshold": c.critical_threshold},
    ),
    StorageBoxBinarySensorDescription(
        key="fills_soon",
        translation_key="fills_soon",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda b, c: (
            False
            if c.days_warning <= 0 or b.days_until_full is None
            else b.days_until_full <= c.days_warning
        ),
        attrs_fn=lambda b, c: {"threshold_days": c.days_warning},
    ),
    StorageBoxBinarySensorDescription(
        key="snapshots_large",
        translation_key="snapshots_large",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda b, c: (
            False
            if c.snapshot_threshold <= 0
            else _at_least(b.snapshot_percent, c.snapshot_threshold)
        ),
        attrs_fn=lambda b, c: {"threshold": c.snapshot_threshold},
    ),
    _access("ssh_enabled"),
    _access("webdav_enabled"),
    _access("samba_enabled"),
    _access("zfs_enabled"),
    _access("reachable_externally"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HetznerStorageBoxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    known: set[int] = set()

    @callback
    def _add_new() -> None:
        new = set(coordinator.data or {}) - known
        if new:
            known.update(new)
            async_add_entities(
                StorageBoxBinarySensor(coordinator, box_id, desc)
                for box_id in new
                for desc in BINARY_SENSORS
            )

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class StorageBoxBinarySensor(StorageBoxEntity, BinarySensorEntity):
    entity_description: StorageBoxBinarySensorDescription

    def __init__(
        self,
        coordinator: StorageBoxCoordinator,
        box_id: int,
        description: StorageBoxBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, box_id, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        box = self.box
        return None if box is None else self.entity_description.value_fn(box, self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        box, fn = self.box, self.entity_description.attrs_fn
        return None if box is None or fn is None else fn(box, self.coordinator)
