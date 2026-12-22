"""Button platform for Harvest Thermal."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import HarvestConfigEntry, HarvestDataUpdateCoordinator
from .entity import HarvestEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HarvestConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Harvest Thermal buttons from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities([HarvestRefreshButton(coordinator)])


class HarvestRefreshButton(HarvestEntity, ButtonEntity):
    """Diagnostic button to trigger an immediate coordinator refresh."""

    _attr_translation_key = "refresh"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator: HarvestDataUpdateCoordinator) -> None:
        """Initialize the refresh button."""
        super().__init__(coordinator, "refresh")

    async def async_press(self) -> None:
        """Bypass caches and trigger an immediate data refresh."""
        await self.coordinator.async_force_refresh()
