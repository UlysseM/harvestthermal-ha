"""Config flow for Harvest Thermal."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    HarvestApiClient,
    HarvestAuthError,
    HarvestConnectionError,
    HarvestInvalidResponseError,
    ProbeResult,
    normalize_base_url,
    normalize_host_id,
)
from .const import CONF_POD_NAME, DEFAULT_NAME, DOMAIN

_LOGGER = logging.getLogger(__name__)

_PASSWORD_SELECTOR = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD)
)


class HarvestConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Harvest Thermal."""

    VERSION = 1
    MINOR_VERSION = 2

    def __init__(self) -> None:
        """Initialize flow state for multi-step setup."""
        super().__init__()
        self._host: str = ""
        self._host_id: str = ""
        self._pod_name: str = ""
        self._auth_required: bool = True

    async def _async_probe_host(self, host: str) -> tuple[str, str, ProbeResult]:
        """Validate host URL and probe GET / for reachability and prefilled pod name."""
        base_url = normalize_base_url(host)
        host_id = normalize_host_id(base_url)
        async with async_create_clientsession(
            self.hass, cookie_jar=aiohttp.DummyCookieJar()
        ) as session:
            client = HarvestApiClient(base_url, session)
            probe = await client.async_probe()
        return base_url, host_id, probe

    async def _async_validate_credentials(
        self, host: str, pod_name: str, password: str
    ) -> None:
        """Verify credentials by fetching data from the Harvest Thermal controller."""
        async with async_create_clientsession(
            self.hass, cookie_jar=aiohttp.DummyCookieJar()
        ) as session:
            client = HarvestApiClient(
                host,
                session,
                password=password or None,
                pod_name=pod_name or None,
            )
            await client.async_get_data()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: ask for the Harvest Pod address and probe its prefilled pod name."""
        errors: dict[str, str] = {}

        if user_input is not None:
            raw_host = user_input[CONF_HOST]
            try:
                base_url, host_id, probe = await self._async_probe_host(raw_host)
            except ValueError:
                errors["base"] = "invalid_host"
            except HarvestConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error probing Harvest Thermal host")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(host_id)
                self._abort_if_unique_id_configured()
                self._host = base_url
                self._host_id = host_id
                self._pod_name = probe.pod_name or ""
                self._auth_required = probe.auth_required
                return await self.async_step_auth()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_HOST): str}),
            errors=errors,
        )

    async def async_step_auth(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: ask for pod name (prefilled from the pod) and password."""
        errors: dict[str, str] = {}
        pod_name_default = self._pod_name

        if user_input is not None:
            pod_name = str(user_input.get(CONF_POD_NAME, "")).strip()
            password = str(user_input.get(CONF_PASSWORD, ""))
            pod_name_default = pod_name
            try:
                await self._async_validate_credentials(self._host, pod_name, password)
            except HarvestAuthError:
                errors["base"] = "invalid_auth"
            except HarvestConnectionError:
                errors["base"] = "cannot_connect"
            except HarvestInvalidResponseError:
                errors["base"] = "invalid_response"
            except Exception:
                _LOGGER.exception("Unexpected error authenticating with Harvest Thermal")
                errors["base"] = "unknown"
            else:
                title_suffix = pod_name or self._host_id
                entry_data: dict[str, Any] = {CONF_HOST: self._host}
                if pod_name:
                    entry_data[CONF_POD_NAME] = pod_name
                if password:
                    entry_data[CONF_PASSWORD] = password
                return self.async_create_entry(
                    title=f"{DEFAULT_NAME} ({title_suffix})",
                    data=entry_data,
                )

        password_key = (
            vol.Required(CONF_PASSWORD)
            if self._auth_required
            else vol.Optional(CONF_PASSWORD, default="")
        )
        return self.async_show_form(
            step_id="auth",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_POD_NAME, default=pod_name_default): str,
                    password_key: _PASSWORD_SELECTOR,
                }
            ),
            description_placeholders={"pod_url": self._host},
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle reauthentication when the Harvest Pod rejects the saved password."""
        self._host = str(entry_data.get(CONF_HOST, ""))
        self._pod_name = str(entry_data.get(CONF_POD_NAME, ""))
        if not self._pod_name and self._host:
            try:
                _, _, probe = await self._async_probe_host(self._host)
                if probe.pod_name:
                    self._pod_name = probe.pod_name
            except Exception:
                pass
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Prompt for updated pod name and password during reauthentication."""
        reauth_entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        pod_name_default = self._pod_name or str(reauth_entry.data.get(CONF_POD_NAME, ""))
        host = str(reauth_entry.data.get(CONF_HOST, self._host))

        if user_input is not None:
            pod_name = str(user_input.get(CONF_POD_NAME, "")).strip()
            password = str(user_input.get(CONF_PASSWORD, ""))
            pod_name_default = pod_name
            try:
                await self._async_validate_credentials(host, pod_name, password)
            except HarvestAuthError:
                errors["base"] = "invalid_auth"
            except HarvestConnectionError:
                errors["base"] = "cannot_connect"
            except HarvestInvalidResponseError:
                errors["base"] = "invalid_response"
            except Exception:
                _LOGGER.exception("Unexpected error during Harvest Thermal reauth")
                errors["base"] = "unknown"
            else:
                updates: dict[str, Any] = {CONF_PASSWORD: password}
                if pod_name:
                    updates[CONF_POD_NAME] = pod_name
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates=updates,
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_POD_NAME, default=pod_name_default): str,
                    vol.Required(CONF_PASSWORD): _PASSWORD_SELECTOR,
                }
            ),
            description_placeholders={"pod_url": host},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of an existing Harvest Thermal entry."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        current_host = str(entry.data.get(CONF_HOST, ""))
        current_pod_name = str(entry.data.get(CONF_POD_NAME, ""))
        current_password = str(entry.data.get(CONF_PASSWORD, ""))

        if user_input is not None:
            raw_host = str(user_input[CONF_HOST])
            pod_name = str(user_input.get(CONF_POD_NAME, "")).strip()
            password = str(user_input.get(CONF_PASSWORD, "")) or current_password
            try:
                base_url, host_id, probe = await self._async_probe_host(raw_host)
                if not pod_name and probe.pod_name:
                    pod_name = probe.pod_name
                await self._async_validate_credentials(base_url, pod_name, password)
            except ValueError:
                errors["base"] = "invalid_host"
            except HarvestAuthError:
                errors["base"] = "invalid_auth"
            except HarvestConnectionError:
                errors["base"] = "cannot_connect"
            except HarvestInvalidResponseError:
                errors["base"] = "invalid_response"
            except Exception:
                _LOGGER.exception("Unexpected error reconfiguring Harvest Thermal host")
                errors["base"] = "unknown"
            else:
                if host_id != entry.unique_id:
                    await self.async_set_unique_id(host_id)
                    self._abort_if_unique_id_configured()
                updates: dict[str, Any] = {CONF_HOST: base_url}
                if pod_name:
                    updates[CONF_POD_NAME] = pod_name
                if password:
                    updates[CONF_PASSWORD] = password
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates=updates,
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=current_host): str,
                    vol.Optional(CONF_POD_NAME, default=current_pod_name): str,
                    vol.Optional(CONF_PASSWORD, default=""): _PASSWORD_SELECTOR,
                }
            ),
            description_placeholders={"pod_url": current_host},
            errors=errors,
        )
