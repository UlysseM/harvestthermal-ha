"""Sensor platform for Harvest Thermal."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    PERCENTAGE,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import HarvestData, THERMOSTAT_CALL_OPTIONS
from .coordinator import HarvestConfigEntry, HarvestDataUpdateCoordinator
from .entity import HarvestEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class HarvestSensorEntityDescription(SensorEntityDescription):
    """Describes a Harvest Thermal sensor entity."""

    value_fn: Callable[[HarvestData], float | str | None]


SENSOR_DESCRIPTIONS: tuple[HarvestSensorEntityDescription, ...] = (
    # Enabled by default (8)
    HarvestSensorEntityDescription(
        key="soc",
        name=None,
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda data: data.soc_percent,
    ),
    HarvestSensorEntityDescription(
        key="power",
        translation_key="heat_pump_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda data: data.power_watts,
    ),
    HarvestSensorEntityDescription(
        key="air_handler_power",
        translation_key="air_handler_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda data: data.air_handler_power,
    ),
    HarvestSensorEntityDescription(
        key="supplemental_heat_pump_power",
        translation_key="supplemental_heat_pump_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda data: data.supplemental_heat_pump_power,
    ),
    HarvestSensorEntityDescription(
        key="circulation_pump_power",
        translation_key="circulation_pump_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: data.circulation_pump_power,
    ),
    HarvestSensorEntityDescription(
        key="dhw_flow",
        translation_key="dhw_flow",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        native_unit_of_measurement=UnitOfVolumeFlowRate.GALLONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        icon="mdi:water-pump",
        value_fn=lambda data: data.dhw_flow_gpm,
    ),
    HarvestSensorEntityDescription(
        key="dhw_total",
        translation_key="dhw_total",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.GALLONS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        icon="mdi:water",
        value_fn=lambda data: data.dhw_total_gal,
    ),
    HarvestSensorEntityDescription(
        key="tank_volume",
        translation_key="tank_volume",
        native_unit_of_measurement=UnitOfVolume.GALLONS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:water-boiler",
        value_fn=lambda data: data.tank_volume,
    ),
    HarvestSensorEntityDescription(
        key="thermostat_call",
        translation_key="thermostat_call",
        device_class=SensorDeviceClass.ENUM,
        options=list(THERMOSTAT_CALL_OPTIONS),
        icon="mdi:thermostat",
        value_fn=lambda data: data.thermostat_call,
    ),
    # Disabled by default (15)
    HarvestSensorEntityDescription(
        key="temp_mid_tank",
        translation_key="temp_mid_tank",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.temp_mid_tank,
    ),
    HarvestSensorEntityDescription(
        key="temp_hot_supply",
        translation_key="temp_hot_supply",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.temp_hot_supply,
    ),
    HarvestSensorEntityDescription(
        key="temp_dhw_supply",
        translation_key="temp_dhw_supply",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.temp_dhw_supply,
    ),
    HarvestSensorEntityDescription(
        key="temp_heating_return",
        translation_key="temp_heating_return",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.temp_heating_return,
    ),
    HarvestSensorEntityDescription(
        key="temp_cold_main",
        translation_key="temp_cold_main",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.temp_cold_main,
    ),
    HarvestSensorEntityDescription(
        key="temp_sanco2_in",
        translation_key="temp_sanco2_in",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.temp_sanco2_in,
    ),
    HarvestSensorEntityDescription(
        key="temp_sanco2_out",
        translation_key="temp_sanco2_out",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.temp_sanco2_out,
    ),
    HarvestSensorEntityDescription(
        key="temp_outdoor",
        translation_key="temp_outdoor",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.temp_outdoor,
    ),
    HarvestSensorEntityDescription(
        key="heater_output",
        translation_key="heater_output",
        native_unit_of_measurement="BTU/h",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        entity_registry_enabled_default=False,
        icon="mdi:fire",
        value_fn=lambda data: data.heater_output_btuh,
    ),
    HarvestSensorEntityDescription(
        key="circulation_pump_flow",
        translation_key="circulation_pump_flow",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        native_unit_of_measurement=UnitOfVolumeFlowRate.GALLONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        entity_registry_enabled_default=False,
        icon="mdi:pump",
        value_fn=lambda data: data.circulation_pump_flow_gpm,
    ),
    HarvestSensorEntityDescription(
        key="heating_flow_total",
        translation_key="heating_flow_total",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.GALLONS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        entity_registry_enabled_default=False,
        icon="mdi:water-sync",
        value_fn=lambda data: data.heating_flow_total_gal,
    ),
    HarvestSensorEntityDescription(
        key="soc_gallons",
        translation_key="soc_gallons",
        native_unit_of_measurement=UnitOfVolume.GALLONS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        icon="mdi:water-boiler",
        value_fn=lambda data: data.raw_soc,
    ),
    HarvestSensorEntityDescription(
        key="operating_mode",
        translation_key="operating_mode",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:cog",
        value_fn=lambda data: data.operating_mode,
    ),
    HarvestSensorEntityDescription(
        key="heating_tier",
        translation_key="heating_tier",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:speedometer",
        value_fn=lambda data: data.heating_tier,
    ),
    HarvestSensorEntityDescription(
        key="heating_capacity",
        translation_key="heating_capacity",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.heating_capacity,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HarvestConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Harvest Thermal sensors from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        HarvestSensorEntity(coordinator, description)
        for description in SENSOR_DESCRIPTIONS
    )


class HarvestSensorEntity(HarvestEntity, SensorEntity):
    """Representation of a Harvest Thermal sensor."""

    entity_description: HarvestSensorEntityDescription

    def __init__(
        self,
        coordinator: HarvestDataUpdateCoordinator,
        description: HarvestSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | str | None:
        """Return the current sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)
