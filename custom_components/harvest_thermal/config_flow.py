"""Config flow for Harvest Thermal."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    HarvestApiClient,
    HarvestConnectionError,
    HarvestInvalidResponseError,
    normalize_base_url,
    normalize_host_id,
)
from .const import DEFAULT_NAME, DOMAIN

_LOGGER = logging.getLogger(__name__)


class HarvestConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Harvest Thermal."""

    VERSION = 1
    MINOR_VERSION = 1

    async def _async_validate_host(self, host: str) -> str:
        """Validate the host URL and verify connectivity to Harvest Thermal."""
        base_url = normalize_base_url(host)
        host_id = normalize_host_id(base_url)
        client = HarvestApiClient(base_url, async_get_clientsession(self.hass))
        await client.async_get_data()
        return host_id

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step where the user enters the controller IP/host."""
        errors: dict[str, str] = {}

        if user_input is not None:
            raw_host = user_input[CONF_HOST]
            try:
                host_id = await self._async_validate_host(raw_host)
            except ValueError:
                errors["base"] = "invalid_host"
            except HarvestConnectionError:
                errors["base"] = "cannot_connect"
            except HarvestInvalidResponseError:
                errors["base"] = "invalid_response"
            except Exception:
                _LOGGER.exception("Unexpected error validating Harvest Thermal host")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(host_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"{DEFAULT_NAME} ({host_id})",
                    data={CONF_HOST: normalize_base_url(raw_host)},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_HOST): str}),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of an existing Harvest Thermal entry."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            raw_host = user_input[CONF_HOST]
            try:
                host_id = await self._async_validate_host(raw_host)
            except ValueError:
                errors["base"] = "invalid_host"
            except HarvestConnectionError:
                errors["base"] = "cannot_connect"
            except HarvestInvalidResponseError:
                errors["base"] = "invalid_response"
            except Exception:
                _LOGGER.exception("Unexpected error reconfiguring Harvest Thermal host")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(host_id)
                self._abort_if_unique_id_configured()
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={CONF_HOST: normalize_base_url(raw_host)},
                )

        current_host = entry.data.get(CONF_HOST, "")
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {vol.Required(CONF_HOST, default=current_host): str}
            ),
            errors=errors,
        )
