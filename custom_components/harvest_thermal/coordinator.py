"""DataUpdateCoordinator for Harvest Thermal."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
import logging
import time

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import HarvestApiClient, HarvestApiError, HarvestAuthError, HarvestData
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN, FORCE_CHARGE_OVERRIDE_DURATION

_LOGGER = logging.getLogger(__name__)

type HarvestConfigEntry = ConfigEntry[HarvestDataUpdateCoordinator]


class HarvestDataUpdateCoordinator(DataUpdateCoordinator[HarvestData]):
    """Coordinator that polls Harvest Thermal and manages optimistic force-charge state."""

    config_entry: HarvestConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: HarvestConfigEntry,
        client: HarvestApiClient,
        device_id: str,
        now_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        """Initialize the Harvest Thermal update coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=DEFAULT_SCAN_INTERVAL,
            always_update=False,
        )
        self.client = client
        self.device_id = device_id
        self._now = now_fn
        self._force_charge_override_value: bool | None = None
        self._force_charge_override_until: float = 0.0

    def _set_force_charge_override(self, value: bool) -> None:
        """Activate or reset the optimistic force-charge override window."""
        self._force_charge_override_value = value
        self._force_charge_override_until = (
            self._now() + FORCE_CHARGE_OVERRIDE_DURATION.total_seconds()
        )

    def _resolve_force_charging(self, api_value: bool) -> bool:
        """Return the forced value while active, clearing early if API matches or timer expires."""
        if self._force_charge_override_value is None:
            return api_value
        if (
            api_value == self._force_charge_override_value
            or self._now() >= self._force_charge_override_until
        ):
            self._force_charge_override_value = None
            return api_value
        return self._force_charge_override_value

    async def _async_update_data(self) -> HarvestData:
        """Fetch latest data from the Harvest Thermal controller."""
        if self._force_charge_override_value is not None:
            self.client.invalidate_cache()

        try:
            data = await self.client.async_get_data()
        except HarvestAuthError as err:
            raise ConfigEntryAuthFailed(
                f"Authentication failed for Harvest Thermal: {err}"
            ) from err
        except HarvestApiError as err:
            raise UpdateFailed(
                f"Error communicating with Harvest Thermal: {err}"
            ) from err

        resolved_force_charging = self._resolve_force_charging(data.force_charging)
        if resolved_force_charging != data.force_charging:
            return replace(data, force_charging=resolved_force_charging)
        return data

    async def async_force_refresh(self) -> None:
        """Bypass endpoint caches and trigger an immediate coordinator refresh."""
        self.client.invalidate_cache()
        await self.async_request_refresh()

    async def async_set_force_charging(self, enabled: bool) -> None:
        """Start or stop force charging and hold the optimistic state until API catches up."""
        try:
            if enabled:
                await self.client.async_start_force_charge()
            else:
                await self.client.async_stop_force_charge()
        except HarvestApiError as err:
            raise HomeAssistantError(
                f"Failed to set force charging: {err}"
            ) from err

        self._set_force_charge_override(enabled)
        if self.data is not None:
            self.async_set_updated_data(replace(self.data, force_charging=enabled))

    async def async_set_away_mode(self, enabled: bool) -> None:
        """Enable or disable Away mode and update coordinator data optimistically."""
        try:
            await self.client.async_set_away_mode(enabled)
        except HarvestApiError as err:
            raise HomeAssistantError(
                f"Failed to set away mode: {err}"
            ) from err

        if self.data is not None:
            self.async_set_updated_data(replace(self.data, away_mode=enabled))

    async def async_set_away_keeps_hot_water(self, enabled: bool) -> None:
        """Enable or disable keeping hot water in Away mode."""
        try:
            await self.client.async_set_away_keeps_hot_water(enabled)
        except HarvestApiError as err:
            raise HomeAssistantError(
                f"Failed to set away mode hot water setting: {err}"
            ) from err

        if self.data is not None:
            self.async_set_updated_data(
                replace(self.data, away_keeps_hot_water=enabled)
            )
