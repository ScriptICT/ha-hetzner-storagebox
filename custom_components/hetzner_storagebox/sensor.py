"""Sensors per storage box."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfInformation, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HetznerStorageBoxConfigEntry, StorageBox, StorageBoxCoordinator
from .entity import StorageBoxEntity


PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class StorageBoxSensorDescription(SensorEntityDescription):
    value_fn: Callable[[StorageBox], Any]


def _size(key: str, fn: Callable[[StorageBox], Any], **kwargs: Any) -> StorageBoxSensorDescription:
    return StorageBoxSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=2,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=fn,
        **kwargs,
    )


SENSORS: tuple[StorageBoxSensorDescription, ...] = (
    _size("used", lambda b: b.used),
    _size("used_data", lambda b: b.used_data),
    _size("used_snapshots", lambda b: b.used_snapshots),
    _size("free", lambda b: b.free),
    _size("capacity", lambda b: b.capacity, entity_category=EntityCategory.DIAGNOSTIC),
    StorageBoxSensorDescription(
        key="usage_percent",
        translation_key="usage_percent",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda b: b.usage_percent,
    ),
    # Growth is a data size per day; using DATA_SIZE lets the user pick MiB/GiB in the UI.
    _size("growth_24h", lambda b: b.growth_24h),
    _size("growth_7d", lambda b: b.growth_7d),
    StorageBoxSensorDescription(
        key="snapshot_percent",
        translation_key="snapshot_percent",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda b: b.snapshot_percent,
    ),
    StorageBoxSensorDescription(
        key="full_date",
        translation_key="full_date",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda b: b.full_date,
    ),
    StorageBoxSensorDescription(
        key="days_until_full",
        translation_key="days_until_full",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        suggested_display_precision=0,
        value_fn=lambda b: b.days_until_full,
    ),
    StorageBoxSensorDescription(
        key="location",
        translation_key="location",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda b: (b.raw.get("location") or {}).get("name"),
    ),
    StorageBoxSensorDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=["active", "initializing", "locked"],
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda b: b.raw.get("status"),
    ),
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
        if not new:
            return
        known.update(new)
        async_add_entities(
            StorageBoxSensor(coordinator, box_id, desc) for box_id in new for desc in SENSORS
        )

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class StorageBoxSensor(StorageBoxEntity, SensorEntity):
    entity_description: StorageBoxSensorDescription

    def __init__(
        self,
        coordinator: StorageBoxCoordinator,
        box_id: int,
        description: StorageBoxSensorDescription,
    ) -> None:
        super().__init__(coordinator, box_id, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        box = self.box
        return None if box is None else self.entity_description.value_fn(box)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        box = self.box
        if box is None:
            return None
        if self.entity_description.key == "location":
            location = box.raw.get("location") or {}
            return {
                "description": location.get("description"),
                "country": location.get("country"),
                "city": location.get("city"),
                "latitude": location.get("latitude"),
                "longitude": location.get("longitude"),
                "network_zone": location.get("network_zone"),
            }
        if self.entity_description.key != "used":
            return None
        location = box.raw.get("location") or {}
        box_type = box.raw.get("storage_box_type") or {}
        return {
            "storage_box_id": box.id,
            "type": box_type.get("name"),
            "location": location.get("name"),
            "city": location.get("city"),
            "server": box.raw.get("server"),
            "username": box.raw.get("username"),
            "created": box.raw.get("created"),
        }
