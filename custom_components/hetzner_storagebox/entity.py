"""Base entity for a single storage box."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import StorageBox, StorageBoxCoordinator


class StorageBoxEntity(CoordinatorEntity[StorageBoxCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: StorageBoxCoordinator, box_id: int, key: str) -> None:
        super().__init__(coordinator)
        self.box_id = box_id
        self._attr_unique_id = f"{box_id}_{key}"
        box = coordinator.data[box_id]
        box_type = box.raw.get("storage_box_type") or {}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(box_id))},
            name=box.name,
            manufacturer="Hetzner",
            model=box_type.get("description") or box_type.get("name"),
            serial_number=box.raw.get("username"),
            configuration_url="https://console.hetzner.com/",
        )

    @property
    def box(self) -> StorageBox | None:
        return (self.coordinator.data or {}).get(self.box_id)

    @property
    def available(self) -> bool:
        return super().available and self.box is not None
