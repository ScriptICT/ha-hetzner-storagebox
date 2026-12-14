"""Button to refresh the data immediately."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HetznerStorageBoxConfigEntry, StorageBoxCoordinator
from .entity import StorageBoxEntity

PARALLEL_UPDATES = 1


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
            async_add_entities(RefreshButton(coordinator, box_id) for box_id in new)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class RefreshButton(StorageBoxEntity, ButtonEntity):
    _attr_translation_key = "refresh"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: StorageBoxCoordinator, box_id: int) -> None:
        super().__init__(coordinator, box_id, "refresh")

    async def async_press(self) -> None:
        await self.coordinator.async_request_refresh()
