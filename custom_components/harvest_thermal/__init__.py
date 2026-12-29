"""The Harvest Thermal integration."""

from __future__ import annotations

import aiohttp

from homeassistant.const import CONF_HOST, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import HarvestApiClient
from .const import CONF_POD_NAME
from .coordinator import HarvestConfigEntry, HarvestDataUpdateCoordinator

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.BUTTON,
]


async def async_setup_entry(hass: HomeAssistant, entry: HarvestConfigEntry) -> bool:
    """Set up Harvest Thermal from a config entry."""
    session = async_create_clientsession(hass, cookie_jar=aiohttp.DummyCookieJar())
    client = HarvestApiClient(
        entry.data[CONF_HOST],
        session,
        password=entry.data.get(CONF_PASSWORD),
        pod_name=entry.data.get(CONF_POD_NAME),
    )
    device_id = entry.unique_id or entry.entry_id
    coordinator = HarvestDataUpdateCoordinator(hass, entry, client, device_id=device_id)

    try:
        await coordinator.async_config_entry_first_refresh()
    except BaseException:
        await client.async_close()
        raise

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HarvestConfigEntry) -> bool:
    """Unload a Harvest Thermal config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.client.async_close()
    return unload_ok
