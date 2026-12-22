"""Binary sensor platform for Harvest Thermal."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import HarvestData
from .coordinator import HarvestConfigEntry, HarvestDataUpdateCoordinator
from .entity import HarvestEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class HarvestBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describes a Harvest Thermal binary sensor entity."""

    value_fn: Callable[[HarvestData], bool | None]


BINARY_SENSOR_DESCRIPTIONS: tuple[HarvestBinarySensorEntityDescription, ...] = (
    # Enabled by default (1)
    HarvestBinarySensorEntityDescription(
        key="charging",
        translation_key="charging",
        device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
        value_fn=lambda data: data.charging,
    ),
    # Disabled by default (4)
    HarvestBinarySensorEntityDescription(
        key="hp_lockout",
        translation_key="hp_lockout",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.hp_lockout,
    ),
    HarvestBinarySensorEntityDescription(
        key="heater_active",
        translation_key="heater_active",
        device_class=BinarySensorDeviceClass.HEAT,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.heater_active,
    ),
    HarvestBinarySensorEntityDescription(
        key="heater_boost",
        translation_key="heater_boost",
        device_class=BinarySensorDeviceClass.HEAT,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.heater_boost,
    ),
    HarvestBinarySensorEntityDescription(
        key="hydro_priority",
        translation_key="hydro_priority",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.hydro_priority,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HarvestConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Harvest Thermal binary sensors from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        HarvestBinarySensorEntity(coordinator, description)
        for description in BINARY_SENSOR_DESCRIPTIONS
    )


class HarvestBinarySensorEntity(HarvestEntity, BinarySensorEntity):
    """Representation of a Harvest Thermal binary sensor."""

    entity_description: HarvestBinarySensorEntityDescription

    def __init__(
        self,
        coordinator: HarvestDataUpdateCoordinator,
        description: HarvestBinarySensorEntityDescription,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        """Return True if the binary sensor is active, False if inactive, or None if unknown."""
        return self.entity_description.value_fn(self.coordinator.data)
