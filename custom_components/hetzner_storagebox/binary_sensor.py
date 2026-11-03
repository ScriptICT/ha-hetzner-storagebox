"""'Almost full' problem sensor per storage box."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HetznerStorageBoxConfigEntry, StorageBoxCoordinator
from .entity import StorageBoxEntity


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
            async_add_entities(NearFullBinarySensor(coordinator, box_id) for box_id in new)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class NearFullBinarySensor(StorageBoxEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_translation_key = "near_full"

    def __init__(self, coordinator: StorageBoxCoordinator, box_id: int) -> None:
        super().__init__(coordinator, box_id, "near_full")

    @property
    def is_on(self) -> bool | None:
        box = self.box
        if box is None or box.usage_percent is None:
            return None
        return box.usage_percent >= self.coordinator.threshold

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"threshold": self.coordinator.threshold}
