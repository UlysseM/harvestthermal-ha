"""The Harvest Thermal integration."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import HarvestApiClient
from .coordinator import HarvestConfigEntry, HarvestDataUpdateCoordinator

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.BUTTON,
]


async def async_setup_entry(hass: HomeAssistant, entry: HarvestConfigEntry) -> bool:
    """Set up Harvest Thermal from a config entry."""
    client = HarvestApiClient(entry.data[CONF_HOST], async_get_clientsession(hass))
    device_id = entry.unique_id or entry.entry_id
    coordinator = HarvestDataUpdateCoordinator(hass, entry, client, device_id=device_id)

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HarvestConfigEntry) -> bool:
    """Unload a Harvest Thermal config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
