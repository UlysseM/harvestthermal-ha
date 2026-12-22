"""Switch platform for Harvest Thermal."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import HarvestData
from .coordinator import HarvestConfigEntry, HarvestDataUpdateCoordinator
from .entity import HarvestEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class HarvestSwitchEntityDescription(SwitchEntityDescription):
    """Describes a Harvest Thermal switch entity."""

    is_on_fn: Callable[[HarvestData], bool | None]
    set_fn: Callable[[HarvestDataUpdateCoordinator, bool], Awaitable[None]]


SWITCH_DESCRIPTIONS: tuple[HarvestSwitchEntityDescription, ...] = (
    # Enabled by default (1)
    HarvestSwitchEntityDescription(
        key="force_charging",
        translation_key="force_charging",
        icon="mdi:lightning-bolt",
        is_on_fn=lambda data: data.force_charging,
        set_fn=lambda coordinator, enabled: coordinator.async_set_force_charging(
            enabled
        ),
    ),
    # Disabled by default (2)
    HarvestSwitchEntityDescription(
        key="away_mode",
        translation_key="away_mode",
        icon="mdi:airplane",
        entity_registry_enabled_default=False,
        is_on_fn=lambda data: data.away_mode,
        set_fn=lambda coordinator, enabled: coordinator.async_set_away_mode(enabled),
    ),
    HarvestSwitchEntityDescription(
        key="away_keeps_hot_water",
        translation_key="away_keeps_hot_water",
        entity_category=EntityCategory.CONFIG,
        icon="mdi:water-thermometer",
        entity_registry_enabled_default=False,
        is_on_fn=lambda data: data.away_keeps_hot_water,
        set_fn=lambda coordinator, enabled: coordinator.async_set_away_keeps_hot_water(
            enabled
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HarvestConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Harvest Thermal switches from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        HarvestSwitchEntity(coordinator, description)
        for description in SWITCH_DESCRIPTIONS
    )


class HarvestSwitchEntity(HarvestEntity, SwitchEntity):
    """Representation of a Harvest Thermal switch."""

    entity_description: HarvestSwitchEntityDescription

    def __init__(
        self,
        coordinator: HarvestDataUpdateCoordinator,
        description: HarvestSwitchEntityDescription,
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        """Return True if the switch is on."""
        return self.entity_description.is_on_fn(self.coordinator.data)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the switch on."""
        await self.entity_description.set_fn(self.coordinator, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the switch off."""
        await self.entity_description.set_fn(self.coordinator, False)
