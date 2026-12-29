"""Unit tests for the Harvest Thermal Home Assistant integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
import json
from pathlib import Path
import sys
import types
from typing import Any, Generic, TypeVar
import unittest


def _install_stubs() -> None:
    """Install lightweight aiohttp, voluptuous, and homeassistant stubs."""
    aiohttp_mod = types.ModuleType("aiohttp")

    class ClientError(Exception):
        pass

    class ClientSession:
        pass

    class DummyCookieJar:
        pass

    aiohttp_mod.ClientError = ClientError
    aiohttp_mod.ClientSession = ClientSession
    aiohttp_mod.DummyCookieJar = DummyCookieJar
    sys.modules["aiohttp"] = aiohttp_mod

    vol_mod = types.ModuleType("voluptuous")

    class Required:
        def __init__(self, key: Any, default: Any = None) -> None:
            self.key = key
            self.default = default

    class Optional:
        def __init__(self, key: Any, default: Any = None) -> None:
            self.key = key
            self.default = default

    class Schema:
        def __init__(self, schema: dict[Any, Any]) -> None:
            self.schema = schema

    vol_mod.Required = Required
    vol_mod.Optional = Optional
    vol_mod.Schema = Schema
    sys.modules["voluptuous"] = vol_mod

    ha_mod = types.ModuleType("homeassistant")
    sys.modules["homeassistant"] = ha_mod

    const_mod = types.ModuleType("homeassistant.const")
    const_mod.CONF_HOST = "host"
    const_mod.CONF_PASSWORD = "password"
    const_mod.PERCENTAGE = "%"

    class EntityCategory(StrEnum):
        CONFIG = "config"
        DIAGNOSTIC = "diagnostic"

    class UnitOfPower(StrEnum):
        WATT = "W"

    class UnitOfTemperature(StrEnum):
        FAHRENHEIT = "°F"

    class UnitOfVolume(StrEnum):
        GALLONS = "gal"

    class UnitOfVolumeFlowRate(StrEnum):
        GALLONS_PER_MINUTE = "gal/min"

    class Platform(StrEnum):
        SENSOR = "sensor"
        BINARY_SENSOR = "binary_sensor"
        SWITCH = "switch"
        BUTTON = "button"

    const_mod.EntityCategory = EntityCategory
    const_mod.UnitOfPower = UnitOfPower
    const_mod.UnitOfTemperature = UnitOfTemperature
    const_mod.UnitOfVolume = UnitOfVolume
    const_mod.UnitOfVolumeFlowRate = UnitOfVolumeFlowRate
    const_mod.Platform = Platform
    sys.modules["homeassistant.const"] = const_mod

    core_mod = types.ModuleType("homeassistant.core")

    class HomeAssistant:
        def __init__(self) -> None:
            self.config_entries = _ConfigEntriesManager()

    class _ConfigEntriesManager:
        def __init__(self) -> None:
            self.forwarded: list[Any] = []
            self.unloaded: list[Any] = []

        async def async_forward_entry_setups(
            self, entry: Any, platforms: list[Any]
        ) -> None:
            self.forwarded.append((entry, platforms))

        async def async_unload_platforms(
            self, entry: Any, platforms: list[Any]
        ) -> bool:
            self.unloaded.append((entry, platforms))
            return True

    core_mod.HomeAssistant = HomeAssistant
    sys.modules["homeassistant.core"] = core_mod

    exc_mod = types.ModuleType("homeassistant.exceptions")

    class HomeAssistantError(Exception):
        pass

    class ConfigEntryAuthFailed(HomeAssistantError):
        pass

    exc_mod.HomeAssistantError = HomeAssistantError
    exc_mod.ConfigEntryAuthFailed = ConfigEntryAuthFailed
    sys.modules["homeassistant.exceptions"] = exc_mod

    ce_mod = types.ModuleType("homeassistant.config_entries")
    T = TypeVar("T")

    class ConfigEntry(Generic[T]):
        def __init__(
            self,
            *,
            entry_id: str = "entry_1",
            unique_id: str | None = "192.168.1.20",
            data: dict[str, Any] | None = None,
        ) -> None:
            self.entry_id = entry_id
            self.unique_id = unique_id
            self.data = data or {}
            self.runtime_data: Any = None

    class AbortFlow(Exception):
        def __init__(self, reason: str) -> None:
            super().__init__(reason)
            self.reason = reason

    class ConfigFlow:
        def __init_subclass__(cls, domain: str | None = None, **kwargs: Any) -> None:
            cls.domain = domain

        def __init__(self) -> None:
            self.hass: Any = None
            self._unique_id: str | None = None
            self._configured_ids: set[str] = set()
            self._reconfigure_entry: Any = None
            self._reauth_entry: Any = None

        async def async_set_unique_id(self, unique_id: str) -> None:
            self._unique_id = unique_id

        def _abort_if_unique_id_configured(self) -> None:
            if self._unique_id in self._configured_ids:
                raise AbortFlow("already_configured")

        def async_create_entry(
            self, *, title: str, data: dict[str, Any]
        ) -> dict[str, Any]:
            return {
                "type": "create_entry",
                "title": title,
                "data": data,
                "unique_id": self._unique_id,
            }

        def async_show_form(
            self,
            *,
            step_id: str,
            data_schema: Any,
            errors: dict[str, str] | None = None,
            description_placeholders: dict[str, str] | None = None,
        ) -> dict[str, Any]:
            return {
                "type": "form",
                "step_id": step_id,
                "data_schema": data_schema,
                "errors": errors or {},
                "description_placeholders": description_placeholders or {},
            }

        def _get_reconfigure_entry(self) -> Any:
            return self._reconfigure_entry

        def _get_reauth_entry(self) -> Any:
            return self._reauth_entry

        def async_update_reload_and_abort(
            self, entry: Any, *, data_updates: dict[str, Any]
        ) -> dict[str, Any]:
            entry.data = {**entry.data, **data_updates}
            reason = (
                "reauth_successful"
                if self._reauth_entry is entry
                else "reconfigure_successful"
            )
            return {
                "type": "abort",
                "reason": reason,
                "data": entry.data,
            }

    ce_mod.ConfigEntry = ConfigEntry
    ce_mod.ConfigFlow = ConfigFlow
    ce_mod.ConfigFlowResult = dict[str, Any]
    ce_mod.AbortFlow = AbortFlow
    sys.modules["homeassistant.config_entries"] = ce_mod

    helpers_mod = types.ModuleType("homeassistant.helpers")
    sys.modules["homeassistant.helpers"] = helpers_mod

    aiohttp_client_mod = types.ModuleType("homeassistant.helpers.aiohttp_client")

    def async_get_clientsession(hass: Any) -> Any:
        return getattr(hass, "_session", None)

    def async_create_clientsession(
        hass: Any, *, cookie_jar: Any = None, **kwargs: Any
    ) -> Any:
        created = getattr(hass, "_created_sessions", None)
        if created is None:
            created = []
            hass._created_sessions = created
        created.append({"cookie_jar": cookie_jar, **kwargs})
        return getattr(hass, "_session", None)

    aiohttp_client_mod.async_get_clientsession = async_get_clientsession
    aiohttp_client_mod.async_create_clientsession = async_create_clientsession
    sys.modules["homeassistant.helpers.aiohttp_client"] = aiohttp_client_mod

    selector_mod = types.ModuleType("homeassistant.helpers.selector")

    class TextSelectorType(StrEnum):
        PASSWORD = "password"
        TEXT = "text"

    class TextSelectorConfig(dict[str, Any]):
        pass

    class TextSelector:
        def __init__(self, config: TextSelectorConfig | None = None) -> None:
            self.config = config or TextSelectorConfig()

    selector_mod.TextSelector = TextSelector
    selector_mod.TextSelectorConfig = TextSelectorConfig
    selector_mod.TextSelectorType = TextSelectorType
    sys.modules["homeassistant.helpers.selector"] = selector_mod

    dr_mod = types.ModuleType("homeassistant.helpers.device_registry")

    @dataclass
    class DeviceInfo:
        identifiers: set[tuple[str, str]]
        name: str
        manufacturer: str
        configuration_url: str | None = None

    dr_mod.DeviceInfo = DeviceInfo
    sys.modules["homeassistant.helpers.device_registry"] = dr_mod

    ep_mod = types.ModuleType("homeassistant.helpers.entity_platform")
    ep_mod.AddEntitiesCallback = Any
    sys.modules["homeassistant.helpers.entity_platform"] = ep_mod

    uc_mod = types.ModuleType("homeassistant.helpers.update_coordinator")

    class UpdateFailed(Exception):
        pass

    class DataUpdateCoordinator(Generic[T]):
        def __init__(
            self,
            hass: Any,
            logger: Any,
            *,
            config_entry: Any = None,
            name: str = "",
            update_interval: timedelta | None = None,
            always_update: bool = True,
        ) -> None:
            self.hass = hass
            self.logger = logger
            self.config_entry = config_entry
            self.name = name
            self.update_interval = update_interval
            self.always_update = always_update
            self.data: Any = None
            self.refresh_requested = 0

        async def async_config_entry_first_refresh(self) -> None:
            self.data = await self._async_update_data()

        async def async_request_refresh(self) -> None:
            self.refresh_requested += 1
            self.data = await self._async_update_data()

        def async_set_updated_data(self, data: Any) -> None:
            self.data = data

        async def _async_update_data(self) -> Any:
            raise NotImplementedError

    class CoordinatorEntity(Generic[T]):
        def __init__(self, coordinator: Any) -> None:
            self.coordinator = coordinator

    uc_mod.UpdateFailed = UpdateFailed
    uc_mod.DataUpdateCoordinator = DataUpdateCoordinator
    uc_mod.CoordinatorEntity = CoordinatorEntity
    sys.modules["homeassistant.helpers.update_coordinator"] = uc_mod

    comp_mod = types.ModuleType("homeassistant.components")
    sys.modules["homeassistant.components"] = comp_mod

    sensor_mod = types.ModuleType("homeassistant.components.sensor")

    class SensorDeviceClass(StrEnum):
        BATTERY = "battery"
        ENUM = "enum"
        POWER = "power"
        TEMPERATURE = "temperature"
        VOLUME_FLOW_RATE = "volume_flow_rate"
        WATER = "water"

    class SensorStateClass(StrEnum):
        MEASUREMENT = "measurement"
        TOTAL_INCREASING = "total_increasing"

    @dataclass(frozen=True, kw_only=True)
    class SensorEntityDescription:
        key: str
        name: str | None = None
        translation_key: str | None = None
        device_class: Any = None
        native_unit_of_measurement: Any = None
        state_class: Any = None
        suggested_display_precision: int | None = None
        entity_category: Any = None
        entity_registry_enabled_default: bool = True
        options: list[str] | None = None
        icon: str | None = None

    class SensorEntity:
        pass

    sensor_mod.SensorDeviceClass = SensorDeviceClass
    sensor_mod.SensorStateClass = SensorStateClass
    sensor_mod.SensorEntityDescription = SensorEntityDescription
    sensor_mod.SensorEntity = SensorEntity
    sys.modules["homeassistant.components.sensor"] = sensor_mod

    bs_mod = types.ModuleType("homeassistant.components.binary_sensor")

    class BinarySensorDeviceClass(StrEnum):
        BATTERY_CHARGING = "battery_charging"
        HEAT = "heat"
        PROBLEM = "problem"

    @dataclass(frozen=True, kw_only=True)
    class BinarySensorEntityDescription:
        key: str
        translation_key: str | None = None
        device_class: Any = None
        entity_category: Any = None
        entity_registry_enabled_default: bool = True

    class BinarySensorEntity:
        pass

    bs_mod.BinarySensorDeviceClass = BinarySensorDeviceClass
    bs_mod.BinarySensorEntityDescription = BinarySensorEntityDescription
    bs_mod.BinarySensorEntity = BinarySensorEntity
    sys.modules["homeassistant.components.binary_sensor"] = bs_mod

    sw_mod = types.ModuleType("homeassistant.components.switch")

    @dataclass(frozen=True, kw_only=True)
    class SwitchEntityDescription:
        key: str
        translation_key: str | None = None
        entity_category: Any = None
        entity_registry_enabled_default: bool = True
        icon: str | None = None

    class SwitchEntity:
        pass

    sw_mod.SwitchEntity = SwitchEntity
    sw_mod.SwitchEntityDescription = SwitchEntityDescription
    sys.modules["homeassistant.components.switch"] = sw_mod

    btn_mod = types.ModuleType("homeassistant.components.button")

    class ButtonEntity:
        pass

    btn_mod.ButtonEntity = ButtonEntity
    sys.modules["homeassistant.components.button"] = btn_mod


_install_stubs()

import aiohttp  # noqa: E402
from homeassistant.config_entries import AbortFlow, ConfigEntry  # noqa: E402
from homeassistant.const import (  # noqa: E402
    CONF_HOST,
    CONF_PASSWORD,
    PERCENTAGE,
    UnitOfPower,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.exceptions import (  # noqa: E402
    ConfigEntryAuthFailed,
    HomeAssistantError,
)
from homeassistant.helpers.selector import (  # noqa: E402
    TextSelector,
    TextSelectorType,
)
from homeassistant.helpers.update_coordinator import UpdateFailed  # noqa: E402

from custom_components.harvest_thermal import (  # noqa: E402
    PLATFORMS,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.harvest_thermal.api import (  # noqa: E402
    HarvestApiClient,
    HarvestAuthError,
    HarvestConnectionError,
    HarvestData,
    HarvestInvalidResponseError,
    compute_circ_pump_flow_gpm,
    compute_dhw_flow_gpm,
    compute_heater_output_btuh,
    compute_soc_percent,
    convert_centiwatts_to_watts,
    extract_pod_name,
    format_operating_mode,
    format_thermostat_call,
    is_charging,
    is_force_charging,
    normalize_base_url,
    normalize_host_id,
    normalize_supplemental_heat_pump_power,
)
from custom_components.harvest_thermal.binary_sensor import (  # noqa: E402
    async_setup_entry as async_setup_binary_sensor,
)
from custom_components.harvest_thermal.button import (  # noqa: E402
    async_setup_entry as async_setup_button,
)
from custom_components.harvest_thermal.config_flow import HarvestConfigFlow  # noqa: E402
from custom_components.harvest_thermal.const import (  # noqa: E402
    CONF_POD_NAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    FORCE_CHARGE_OVERRIDE_DURATION,
    PROPERTIES_REFRESH_INTERVAL,
)
from custom_components.harvest_thermal.coordinator import (  # noqa: E402
    HarvestDataUpdateCoordinator,
)
from custom_components.harvest_thermal.sensor import (  # noqa: E402
    async_setup_entry as async_setup_sensor,
)
from custom_components.harvest_thermal.switch import (  # noqa: E402
    async_setup_entry as async_setup_switch,
)


class _FakeHeaders(dict[str, str]):
    def getall(self, key: str, default: list[str] | None = None) -> list[str]:
        val = self.get(key)
        if val is None:
            return [] if default is None else default
        return [val] if isinstance(val, str) else list(val)


class _FakeMorsel:
    def __init__(self, value: str) -> None:
        self.value = value


class _FakeResponse:
    def __init__(
        self,
        status: int,
        payload: Any = None,
        json_err: Exception | None = None,
        *,
        text_body: str = "",
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
    ) -> None:
        self.status = status
        self._payload = payload
        self._json_err = json_err
        self._text_body = text_body
        self.headers = _FakeHeaders(headers or {})
        self.cookies = {k: _FakeMorsel(v) for k, v in (cookies or {}).items()}

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    async def json(self, content_type: Any = None) -> Any:
        if self._json_err is not None:
            raise self._json_err
        return self._payload

    async def text(self) -> str:
        return self._text_body


class _FakeSession:
    def __init__(self) -> None:
        self.get_responses: dict[str, Any] = {}
        self.post_responses: dict[str, Any] = {}
        self.calls: list[tuple[str, str, Any]] = []
        self.call_headers: list[dict[str, str] | None] = []
        self.get_counts: dict[str, int] = {}
        self.close_count: int = 0

    async def __aenter__(self) -> _FakeSession:
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()

    async def close(self) -> None:
        self.close_count += 1

    def _resolve(self, mapping: dict[str, Any], url: str, default_status: int) -> _FakeResponse:
        resp = mapping.get(url, _FakeResponse(default_status))
        if isinstance(resp, list):
            resp = resp.pop(0) if len(resp) > 1 else resp[0]
        if isinstance(resp, Exception):
            raise resp
        return resp

    def get(self, url: str, headers: dict[str, str] | None = None) -> _FakeResponse:
        self.calls.append(("GET", url, None))
        self.call_headers.append(headers)
        self.get_counts[url] = self.get_counts.get(url, 0) + 1
        return self._resolve(self.get_responses, url, 404)

    def post(
        self,
        url: str,
        json: Any = None,
        data: Any = None,
        headers: dict[str, str] | None = None,
        allow_redirects: bool = True,
    ) -> _FakeResponse:
        self.calls.append(("POST", url, data if data is not None else json))
        self.call_headers.append(headers)
        return self._resolve(self.post_responses, url, 200)


class TestHarvestApi(unittest.IsolatedAsyncioTestCase):
    """Tests for api.py."""

    def test_helpers(self) -> None:
        self.assertEqual(normalize_base_url("192.168.1.20/"), "http://192.168.1.20")
        self.assertEqual(
            normalize_base_url("http://harvest.local:8080/"),
            "http://harvest.local:8080",
        )
        self.assertEqual(
            normalize_host_id("HTTP://Harvest.Local:8080/"), "harvest.local:8080"
        )
        with self.assertRaises(ValueError):
            normalize_base_url("   ")

        self.assertAlmostEqual(compute_soc_percent(92.0, 100.0), 50.0, places=6)
        self.assertAlmostEqual(compute_soc_percent(77.28, 100.0), 42.0, places=6)
        self.assertEqual(compute_soc_percent(50.0, 0.0), 0.0)

        self.assertFalse(is_charging(500.0))
        self.assertTrue(is_charging(500.1))
        self.assertTrue(is_force_charging(4))
        self.assertFalse(is_force_charging(1))
        self.assertFalse(is_force_charging(None))

        self.assertEqual(compute_dhw_flow_gpm(0.5, 86.6, 73.2, 80.1), 0.97)
        self.assertIsNone(compute_dhw_flow_gpm(-1.0, 86.6, 73.2, 80.1))
        self.assertEqual(compute_circ_pump_flow_gpm(32.0), 30.0)
        self.assertEqual(compute_heater_output_btuh(0.36665, 86.6, 81.7), 843.0)

        mapping = {"5": "HEAT", "2": "AC", "1": "OFF"}
        self.assertEqual(format_thermostat_call(5, mapping, False), "Heat Stage 1")
        self.assertEqual(format_thermostat_call(5, mapping, True), "Heat Stage 2")
        self.assertEqual(format_thermostat_call(2, mapping, False), "AC")
        self.assertEqual(format_operating_mode(3), "Automatic")

        self.assertEqual(normalize_supplemental_heat_pump_power(245.2), 0.0)
        self.assertEqual(normalize_supplemental_heat_pump_power(260.0), 0.0)
        self.assertEqual(normalize_supplemental_heat_pump_power(260.1), 260.1)
        self.assertEqual(normalize_supplemental_heat_pump_power(1200.0), 1200.0)
        self.assertEqual(convert_centiwatts_to_watts(47.4), 0.47)
        self.assertEqual(convert_centiwatts_to_watts(3000.0), 30.0)

    async def test_extended_poll_and_post_controls(self) -> None:
        session = _FakeSession()
        session.get_responses["http://192.168.1.20/api/properties"] = _FakeResponse(
            200,
            {
                "data": {
                    "tank": {
                        "primary": {"volume": 119},
                        "secondary": {"volume": 0},
                        "soc_multiplier": 1.84,
                    },
                    "ts": {"soc": {"data": 71.25}},
                }
            },
        )
        session.get_responses["http://192.168.1.20/api/installer-data"] = (
            _FakeResponse(
                200,
                {
                    "data": {
                        "actual_data": {"mode": 3},
                        "thermostat_call_mapping": {"5": "HEAT", "1": "OFF"},
                        "snapshot": {
                            "P1": 1038.2,
                            "P2": 26.6,
                            "P4": 47.4,
                            "P6": 245.2,
                            "DR_STATE": 4,
                            "SOC": 71.25,
                            "T1": 86.6,
                            "T2": 73.2,
                            "T3": 81.7,
                            "T4": 109.4,
                            "T5": 78.9,
                            "T6": None,
                            "T6_ESTIMATE": 143.4,
                            "T7": 42.6,
                            "T10": 80.1,
                            "F1": 9966.21,
                            "F2": 31037.76,
                            "DF1": 0.5,
                            "DF2": 0.36665,
                            "CALL": 5,
                            "MODE": 3,
                            "Q": 12.0,
                            "Q_TIER": "Medium",
                            "HP_LOCKOUT": False,
                            "HEATER_STATE": 1,
                            "HEATER_BOOST": False,
                        },
                    }
                },
            )
        )
        session.get_responses["http://192.168.1.20/htphysics/control-state"] = (
            _FakeResponse(
                200,
                {
                    "data": {
                        "vacation": {"active": False},
                        "keepsHotWater": {"enabled": True},
                        "hydroPriority": {"enabled": False},
                    }
                },
            )
        )

        client = HarvestApiClient("192.168.1.20", session)  # type: ignore[arg-type]
        data = await client.async_get_data()
        self.assertEqual(data.tank_volume, 119.0)
        self.assertAlmostEqual(
            data.soc_percent, (71.25 / (119.0 * 1.84)) * 100.0, places=5
        )
        self.assertEqual(data.air_handler_power, 26.6)
        self.assertEqual(data.supplemental_heat_pump_power, 0.0)
        self.assertEqual(data.circulation_pump_power, 0.47)
        self.assertEqual(data.dhw_flow_gpm, 0.97)
        self.assertEqual(data.dhw_total_gal, 9966.21)
        self.assertEqual(data.circulation_pump_flow_gpm, 0.34)
        self.assertEqual(data.heating_flow_total_gal, 31037.76)
        self.assertEqual(data.heater_output_btuh, 843.0)
        self.assertEqual(data.temp_mid_tank, 109.4)
        self.assertEqual(data.temp_sanco2_out, 143.4)
        self.assertEqual(data.temp_outdoor, 42.6)
        self.assertEqual(data.thermostat_call, "Heat Stage 1")
        self.assertEqual(data.operating_mode, "Automatic")
        self.assertEqual(data.heating_tier, "Medium")
        self.assertEqual(data.heating_capacity, 12.0)
        self.assertFalse(data.hp_lockout)
        self.assertTrue(data.heater_active)
        self.assertFalse(data.heater_boost)
        self.assertFalse(data.away_mode)
        self.assertTrue(data.away_keeps_hot_water)
        self.assertFalse(data.hydro_priority)
        self.assertTrue(data.force_charging)

        # Control POST calls
        await client.async_start_force_charge()
        await client.async_stop_force_charge()
        await client.async_set_away_mode(True)
        await client.async_set_away_keeps_hot_water(False)
        self.assertEqual(
            session.calls[-4:],
            [
                ("POST", "http://192.168.1.20/charge-now", None),
                ("POST", "http://192.168.1.20/charge-now-cancel", None),
                (
                    "POST",
                    "http://192.168.1.20/htphysics/vacation-mode",
                    {"vacationMode": True, "startTime": None, "endTime": None},
                ),
                (
                    "POST",
                    "http://192.168.1.20/htphysics/away-mode-keeps-hot-water",
                    {"enabled": False},
                ),
            ],
        )

    async def test_endpoint_caching_and_404_control_state(self) -> None:
        now = 1000.0
        session = _FakeSession()
        session.get_responses["http://192.168.1.20/api/properties"] = _FakeResponse(
            200,
            {
                "data": {
                    "tank": {"primary": {"volume": 100}},
                    "ts": {"soc": {"data": 92}},
                }
            },
        )
        session.get_responses["http://192.168.1.20/api/installer-data"] = (
            _FakeResponse(
                200,
                {
                    "data": {
                        "snapshot": {
                            "P1": 700,
                            "SOC": 92,
                            "SECONDS_UNTIL_NEXT_UPDATE": 20,
                        }
                    }
                },
            )
        )
        # /htphysics/control-state returns 404 (non-fatal)
        client = HarvestApiClient(
            "192.168.1.20", session, now_fn=lambda: now  # type: ignore[arg-type]
        )

        # Poll 1: hits all 3 endpoints
        data1 = await client.async_get_data()
        self.assertAlmostEqual(data1.soc_percent, 50.0)
        self.assertIsNone(data1.away_mode)
        self.assertEqual(
            session.get_counts["http://192.168.1.20/api/properties"], 1
        )
        self.assertEqual(
            session.get_counts["http://192.168.1.20/api/installer-data"], 1
        )
        self.assertEqual(
            session.get_counts["http://192.168.1.20/htphysics/control-state"], 1
        )

        # Poll 2 at +5s: all 3 served from cache
        now += 5.0
        await client.async_get_data()
        self.assertEqual(
            session.get_counts["http://192.168.1.20/api/properties"], 1
        )
        self.assertEqual(
            session.get_counts["http://192.168.1.20/api/installer-data"], 1
        )
        self.assertEqual(
            session.get_counts["http://192.168.1.20/htphysics/control-state"], 1
        )

        # Poll 3 at +20s: installer-data refreshes, properties skipped (snapshot.SOC present), control cached
        now += 15.0
        await client.async_get_data()
        self.assertEqual(
            session.get_counts["http://192.168.1.20/api/properties"], 1
        )
        self.assertEqual(
            session.get_counts["http://192.168.1.20/api/installer-data"], 2
        )
        self.assertEqual(
            session.get_counts["http://192.168.1.20/htphysics/control-state"], 1
        )

        # Poll 4 at +35s: control-state (30s) expires
        now += 15.0
        await client.async_get_data()
        self.assertEqual(
            session.get_counts["http://192.168.1.20/htphysics/control-state"], 2
        )

        # invalidate_cache bypasses installer and control caches immediately
        client.invalidate_cache()
        await client.async_get_data()
        self.assertEqual(
            session.get_counts["http://192.168.1.20/api/installer-data"], 3
        )
        self.assertEqual(
            session.get_counts["http://192.168.1.20/htphysics/control-state"], 3
        )

        # After 1 hour, /api/properties refreshes
        now += PROPERTIES_REFRESH_INTERVAL.total_seconds()
        await client.async_get_data()
        self.assertEqual(
            session.get_counts["http://192.168.1.20/api/properties"], 2
        )

    async def test_api_errors(self) -> None:
        session = _FakeSession()
        session.get_responses["http://192.168.1.20/api/installer-data"] = (
            aiohttp.ClientError("down")
        )
        client = HarvestApiClient("192.168.1.20", session)  # type: ignore[arg-type]
        with self.assertRaises(HarvestConnectionError):
            await client.async_get_data()

        session.get_responses["http://192.168.1.20/api/installer-data"] = (
            _FakeResponse(200, {"data": {"snapshot": {"P1": 100}}})
        )
        session.get_responses["http://192.168.1.20/api/properties"] = _FakeResponse(
            200, {"data": {}}
        )
        with self.assertRaises(HarvestInvalidResponseError):
            await client.async_get_data()

    async def test_extract_pod_name_and_probe(self) -> None:
        login_html = (
            '<html><head><meta name="pod-name" content="TestPod1234"></head>'
            '<body><form><input name="username" value="TestPod1234"></form></body></html>'
        )
        self.assertEqual(extract_pod_name(login_html), "TestPod1234")
        input_only_html = '<input type="text" name="username" value="HarvestPod9999" />'
        self.assertEqual(extract_pod_name(input_only_html), "HarvestPod9999")
        self.assertIsNone(extract_pod_name("<html><body>no pod</body></html>"))

        session = _FakeSession()
        session.get_responses["http://192.168.1.20/"] = _FakeResponse(
            401,
            text_body=login_html,
            headers={"X-Harvest-Login": "required"},
        )
        client = HarvestApiClient("192.168.1.20", session)  # type: ignore[arg-type]
        probe = await client.async_probe()
        self.assertTrue(probe.auth_required)
        self.assertEqual(probe.pod_name, "TestPod1234")

        session.get_responses["http://192.168.1.20/"] = _FakeResponse(
            200, text_body="<html><body>open pod</body></html>"
        )
        probe_open = await client.async_probe()
        self.assertFalse(probe_open.auth_required)
        self.assertIsNone(probe_open.pod_name)

    async def test_auth_login_and_401_retry(self) -> None:
        session = _FakeSession()
        session.get_responses["http://192.168.1.20/api/installer-data"] = [
            _FakeResponse(401, headers={"X-Harvest-Login": "required"}),
            _FakeResponse(200, {"data": {"snapshot": {"P1": 600, "SOC": 92}}}),
        ]
        session.get_responses["http://192.168.1.20/api/properties"] = _FakeResponse(
            200,
            {
                "data": {
                    "tank": {"primary": {"volume": 100}},
                    "ts": {"soc": {"data": 92}},
                }
            },
        )
        session.post_responses["http://192.168.1.20/login"] = _FakeResponse(
            303, cookies={"ia_session": "tok123"}
        )
        session.post_responses["http://192.168.1.20/charge-now"] = [
            _FakeResponse(401),
            _FakeResponse(200),
        ]

        client = HarvestApiClient(
            "192.168.1.20",
            session,  # type: ignore[arg-type]
            password="Connect2harvest!",
            pod_name="TestPod1234",
        )
        data = await client.async_get_data()
        self.assertAlmostEqual(data.soc_percent, 50.0)
        # Login was posted with username + password + next
        login_calls = [c for c in session.calls if c[1].endswith("/login")]
        self.assertEqual(len(login_calls), 1)
        self.assertEqual(
            login_calls[0][2],
            {
                "password": "Connect2harvest!",
                "next": "/",
                "username": "TestPod1234",
            },
        )
        # Subsequent GETs carried the ia_session cookie header
        self.assertTrue(
            any(
                h and h.get("Cookie") == "ia_session=tok123"
                for h in session.call_headers
            )
        )

        # POST 401 triggers re-login and succeeds on retry
        await client.async_start_force_charge()
        login_calls = [c for c in session.calls if c[1].endswith("/login")]
        self.assertEqual(len(login_calls), 2)

        # Missing password raises HarvestAuthError immediately on 401
        no_pw_session = _FakeSession()
        no_pw_session.get_responses["http://192.168.1.20/api/installer-data"] = (
            _FakeResponse(401)
        )
        no_pw_client = HarvestApiClient("192.168.1.20", no_pw_session)  # type: ignore[arg-type]
        with self.assertRaises(HarvestAuthError):
            await no_pw_client.async_get_data()

        # Wrong password raises HarvestAuthError
        bad_pw_session = _FakeSession()
        bad_pw_session.get_responses["http://192.168.1.20/api/installer-data"] = (
            _FakeResponse(401)
        )
        bad_pw_session.post_responses["http://192.168.1.20/login"] = _FakeResponse(401)
        bad_pw_client = HarvestApiClient(
            "192.168.1.20", bad_pw_session, password="wrong"  # type: ignore[arg-type]
        )
        with self.assertRaises(HarvestAuthError):
            await bad_pw_client.async_get_data()


class _FakeClient:
    def __init__(self) -> None:
        self.base_url = "http://192.168.1.20"
        self.data = HarvestData(
            tank_volume=119.0,
            raw_soc=77.28,
            soc_percent=42.0,
            power_watts=750.0,
            charging=True,
            force_charging=False,
            air_handler_power=26.6,
            supplemental_heat_pump_power=0.0,
            circulation_pump_power=0.47,
            dhw_flow_gpm=0.97,
            dhw_total_gal=9966.21,
            temp_mid_tank=109.4,
            thermostat_call="Heat Stage 1",
            hp_lockout=False,
            away_mode=False,
            away_keeps_hot_water=True,
            hydro_priority=False,
        )
        self.get_error: Exception | None = None
        self.post_error: Exception | None = None
        self.post_calls: list[bool] = []
        self.away_calls: list[bool] = []
        self.away_hw_calls: list[bool] = []
        self.invalidated = 0

    def invalidate_cache(self) -> None:
        self.invalidated += 1

    async def async_get_data(self) -> HarvestData:
        if self.get_error is not None:
            raise self.get_error
        return self.data

    async def async_start_force_charge(self) -> None:
        self.post_calls.append(True)
        if self.post_error is not None:
            raise self.post_error

    async def async_stop_force_charge(self) -> None:
        self.post_calls.append(False)
        if self.post_error is not None:
            raise self.post_error

    async def async_set_away_mode(self, enabled: bool) -> None:
        self.away_calls.append(enabled)
        if self.post_error is not None:
            raise self.post_error

    async def async_set_away_keeps_hot_water(self, enabled: bool) -> None:
        self.away_hw_calls.append(enabled)
        if self.post_error is not None:
            raise self.post_error


class TestCoordinatorAndEntities(unittest.IsolatedAsyncioTestCase):
    """Tests for coordinator, platforms, translations, and setup."""

    async def test_coordinator_defaults_and_override(self) -> None:
        self.assertEqual(DEFAULT_SCAN_INTERVAL, timedelta(seconds=30))
        self.assertEqual(FORCE_CHARGE_OVERRIDE_DURATION, timedelta(seconds=45))

        now = 100.0
        hass = HomeAssistant()
        entry = ConfigEntry(data={CONF_HOST: "http://192.168.1.20"})
        client = _FakeClient()
        coord = HarvestDataUpdateCoordinator(
            hass, entry, client, device_id="192.168.1.20", now_fn=lambda: now  # type: ignore[arg-type]
        )
        self.assertFalse(coord.always_update)
        self.assertEqual(coord.update_interval, timedelta(seconds=30))

        await coord.async_config_entry_first_refresh()
        self.assertFalse(coord.data.force_charging)

        # Turn ON while API still reports False -> immediately True and invalidates cache during polls
        await coord.async_set_force_charging(True)
        self.assertTrue(coord.data.force_charging)
        self.assertEqual(client.post_calls, [True])

        now = 130.0
        prev_inv = client.invalidated
        await coord.async_request_refresh()
        self.assertGreater(client.invalidated, prev_inv)
        self.assertTrue(coord.data.force_charging)

        now = 145.0  # expires -> reverts to API False
        await coord.async_request_refresh()
        self.assertFalse(coord.data.force_charging)

        # Early clear when API catches up
        await coord.async_set_force_charging(True)
        now = 165.0
        client.data = HarvestData(119.0, 77.28, 42.0, 750.0, True, True)
        await coord.async_request_refresh()
        self.assertTrue(coord.data.force_charging)
        now = 170.0
        client.data = HarvestData(119.0, 77.28, 42.0, 750.0, True, False)
        await coord.async_request_refresh()
        self.assertFalse(coord.data.force_charging)

        # Away mode optimistic updates
        await coord.async_set_away_mode(True)
        self.assertTrue(coord.data.away_mode)
        await coord.async_set_away_keeps_hot_water(False)
        self.assertFalse(coord.data.away_keeps_hot_water)

        # Error handling
        client.post_error = HarvestConnectionError("boom")
        with self.assertRaises(HomeAssistantError):
            await coord.async_set_away_mode(False)

        client.get_error = HarvestConnectionError("offline")
        with self.assertRaises(UpdateFailed):
            await coord._async_update_data()

        client.get_error = HarvestAuthError("bad password")
        with self.assertRaises(ConfigEntryAuthFailed):
            await coord._async_update_data()

    async def test_all_33_entities_and_translations(self) -> None:
        hass = HomeAssistant()
        entry = ConfigEntry(
            unique_id="192.168.1.20", data={CONF_HOST: "http://192.168.1.20"}
        )
        client = _FakeClient()
        coord = HarvestDataUpdateCoordinator(
            hass, entry, client, device_id="192.168.1.20"  # type: ignore[arg-type]
        )
        await coord.async_config_entry_first_refresh()
        entry.runtime_data = coord

        sensors: list[Any] = []
        await async_setup_sensor(hass, entry, sensors.extend)
        self.assertEqual(len(sensors), 24)
        sensor_by_key = {s.entity_description.key: s for s in sensors}
        self.assertEqual(
            sensor_by_key["soc"].entity_description.native_unit_of_measurement,
            PERCENTAGE,
        )
        self.assertAlmostEqual(sensor_by_key["soc"].native_value, 42.0)
        self.assertEqual(
            sensor_by_key["air_handler_power"].entity_description.native_unit_of_measurement,
            UnitOfPower.WATT,
        )
        self.assertEqual(sensor_by_key["air_handler_power"].native_value, 26.6)
        self.assertEqual(
            sensor_by_key["dhw_flow"].entity_description.native_unit_of_measurement,
            UnitOfVolumeFlowRate.GALLONS_PER_MINUTE,
        )
        self.assertEqual(sensor_by_key["dhw_flow"].native_value, 0.97)
        self.assertEqual(
            sensor_by_key["dhw_total"].entity_description.native_unit_of_measurement,
            UnitOfVolume.GALLONS,
        )
        self.assertEqual(sensor_by_key["dhw_total"].native_value, 9966.21)
        self.assertEqual(
            sensor_by_key["thermostat_call"].entity_description.device_class, "enum"
        )
        self.assertEqual(
            len(sensor_by_key["thermostat_call"].entity_description.options), 7
        )
        self.assertEqual(sensor_by_key["circulation_pump_power"].native_value, 0.47)
        self.assertTrue(sensor_by_key["soc"]._attr_has_entity_name)
        self.assertEqual(
            sensor_by_key["soc"]._attr_device_info.identifiers,
            {(DOMAIN, "192.168.1.20")},
        )

        binaries: list[Any] = []
        await async_setup_binary_sensor(hass, entry, binaries.extend)
        self.assertEqual(len(binaries), 5)
        bin_by_key = {b.entity_description.key: b for b in binaries}
        self.assertTrue(bin_by_key["charging"].is_on)
        self.assertFalse(bin_by_key["hp_lockout"].is_on)

        switches: list[Any] = []
        await async_setup_switch(hass, entry, switches.extend)
        self.assertEqual(len(switches), 3)
        sw_by_key = {sw.entity_description.key: sw for sw in switches}
        await sw_by_key["force_charging"].async_turn_on()
        self.assertTrue(sw_by_key["force_charging"].is_on)
        await sw_by_key["away_mode"].async_turn_on()
        self.assertTrue(sw_by_key["away_mode"].is_on)
        await sw_by_key["away_keeps_hot_water"].async_turn_off()
        self.assertFalse(sw_by_key["away_keeps_hot_water"].is_on)

        buttons: list[Any] = []
        await async_setup_button(hass, entry, buttons.extend)
        self.assertEqual(len(buttons), 1)
        prev_inv = client.invalidated
        before = coord.refresh_requested
        await buttons[0].async_press()
        self.assertEqual(coord.refresh_requested, before + 1)
        self.assertGreater(client.invalidated, prev_inv)

        # Verify enabled-by-default vs disabled-by-default split (12 enabled, 21 disabled)
        enabled_keys = {
            e.entity_description.key
            for e in [*sensors, *binaries, *switches]
            if e.entity_description.entity_registry_enabled_default
        }
        disabled_keys = {
            e.entity_description.key
            for e in [*sensors, *binaries, *switches]
            if not e.entity_description.entity_registry_enabled_default
        }
        self.assertEqual(
            enabled_keys,
            {
                "soc",
                "power",
                "air_handler_power",
                "supplemental_heat_pump_power",
                "circulation_pump_power",
                "dhw_flow",
                "dhw_total",
                "tank_volume",
                "thermostat_call",
                "charging",
                "force_charging",
            },
        )
        self.assertEqual(len(disabled_keys), 21)

        # Verify strings.json has every entity translation_key
        strings_path = (
            Path(__file__).resolve().parents[1]
            / "custom_components"
            / "harvest_thermal"
            / "strings.json"
        )
        strings = json.loads(strings_path.read_text())
        self.assertIsNone(sensor_by_key["soc"].entity_description.name)
        self.assertIsNone(sensor_by_key["soc"].entity_description.translation_key)
        for s in sensors:
            if s.entity_description.translation_key is not None:
                self.assertIn(
                    s.entity_description.translation_key, strings["entity"]["sensor"]
                )
        for b in binaries:
            self.assertIn(
                b.entity_description.translation_key, strings["entity"]["binary_sensor"]
            )
        for sw in switches:
            self.assertIn(sw.entity_description.translation_key, strings["entity"]["switch"])
        self.assertIn("refresh", strings["entity"]["button"])

        # Entry setup & unload
        session = _FakeSession()
        session.get_responses["http://192.168.1.20/api/properties"] = _FakeResponse(
            200,
            {
                "data": {
                    "tank": {"primary": {"volume": 100}},
                    "ts": {"soc": {"data": 92}},
                }
            },
        )
        session.get_responses["http://192.168.1.20/api/installer-data"] = (
            _FakeResponse(200, {"data": {"snapshot": {"P1": 600}}})
        )
        hass._session = session  # type: ignore[attr-defined]
        ok = await async_setup_entry(hass, entry)
        self.assertTrue(ok)
        self.assertEqual(len(hass._created_sessions), 1)  # type: ignore[attr-defined]
        self.assertIsInstance(
            hass._created_sessions[0]["cookie_jar"],  # type: ignore[attr-defined]
            aiohttp.DummyCookieJar,
        )
        self.assertEqual(session.close_count, 0)
        self.assertEqual(len(hass.config_entries.forwarded), 1)
        self.assertEqual(hass.config_entries.forwarded[0][1], PLATFORMS)
        self.assertTrue(await async_unload_entry(hass, entry))
        self.assertEqual(len(hass.config_entries.unloaded), 1)
        self.assertEqual(session.close_count, 1)

        # Failed first refresh closes the dedicated session
        bad_session = _FakeSession()
        bad_session.get_responses["http://192.168.1.20/api/installer-data"] = (
            aiohttp.ClientError("offline")
        )
        hass._session = bad_session  # type: ignore[attr-defined]
        with self.assertRaises(UpdateFailed):
            await async_setup_entry(hass, entry)
        self.assertEqual(bad_session.close_count, 1)


class TestConfigFlow(unittest.IsolatedAsyncioTestCase):
    """Tests for config_flow.py."""

    async def test_user_auth_reauth_and_reconfigure_flows(self) -> None:
        login_html = (
            '<html><head><meta name="pod-name" content="TestPod1234"></head>'
            '<body><input name="username" value="TestPod1234"></body></html>'
        )
        session = _FakeSession()
        session.get_responses["http://192.168.1.20/"] = _FakeResponse(
            401, text_body=login_html, headers={"X-Harvest-Login": "required"}
        )
        session.post_responses["http://192.168.1.20/login"] = _FakeResponse(
            303, cookies={"ia_session": "tok123"}
        )
        session.get_responses["http://192.168.1.20/api/properties"] = _FakeResponse(
            200,
            {
                "data": {
                    "tank": {"primary": {"volume": 100}},
                    "ts": {"soc": {"data": 92}},
                }
            },
        )
        session.get_responses["http://192.168.1.20/api/installer-data"] = [
            _FakeResponse(401, headers={"X-Harvest-Login": "required"}),
            _FakeResponse(200, {"data": {"snapshot": {"P1": 600}}}),
        ]

        flow = HarvestConfigFlow()
        flow.hass = HomeAssistant()
        flow.hass._session = session

        # Step 1: initial form asks for host
        form = await flow.async_step_user()
        self.assertEqual(form["type"], "form")
        self.assertEqual(form["step_id"], "user")

        # Submitting host probes GET / and advances to step 2 (auth) with prefilled pod name
        auth_form = await flow.async_step_user({CONF_HOST: "192.168.1.20"})
        self.assertEqual(auth_form["type"], "form")
        self.assertEqual(auth_form["step_id"], "auth")
        self.assertEqual(
            auth_form["description_placeholders"], {"pod_url": "http://192.168.1.20"}
        )
        schema_keys = {k.key: k for k in auth_form["data_schema"].schema}
        self.assertEqual(schema_keys[CONF_POD_NAME].default, "TestPod1234")
        auth_pw_field = auth_form["data_schema"].schema[schema_keys[CONF_PASSWORD]]
        self.assertIsInstance(auth_pw_field, TextSelector)
        self.assertEqual(auth_pw_field.config["type"], TextSelectorType.PASSWORD)

        # Step 2: submitting credentials validates and creates entry
        result = await flow.async_step_auth(
            {CONF_POD_NAME: "TestPod1234", CONF_PASSWORD: "Connect2harvest!"}
        )
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["unique_id"], "192.168.1.20")
        self.assertEqual(result["title"], "Harvest Thermal (TestPod1234)")
        self.assertEqual(result["data"][CONF_HOST], "http://192.168.1.20")
        self.assertEqual(result["data"][CONF_POD_NAME], "TestPod1234")
        self.assertEqual(result["data"][CONF_PASSWORD], "Connect2harvest!")

        # Duplicate host aborts on step 1
        flow._configured_ids.add("192.168.1.20")
        with self.assertRaises(AbortFlow):
            await flow.async_step_user({CONF_HOST: "192.168.1.20"})

        # Invalid host shows error on step 1
        invalid = await flow.async_step_user({CONF_HOST: "   "})
        self.assertEqual(invalid["errors"]["base"], "invalid_host")

        # Unreachable host shows cannot_connect on step 1
        session.get_responses["http://10.0.0.5/"] = aiohttp.ClientError("timeout")
        conn_err = await flow.async_step_user({CONF_HOST: "10.0.0.5"})
        self.assertEqual(conn_err["errors"]["base"], "cannot_connect")

        # Invalid auth shows invalid_auth on step 2
        session.get_responses["http://10.0.0.7/"] = _FakeResponse(
            401, text_body=login_html, headers={"X-Harvest-Login": "required"}
        )
        session.get_responses["http://10.0.0.7/api/installer-data"] = _FakeResponse(401)
        session.post_responses["http://10.0.0.7/login"] = _FakeResponse(401)
        step2 = await flow.async_step_user({CONF_HOST: "10.0.0.7"})
        self.assertEqual(step2["step_id"], "auth")
        auth_err = await flow.async_step_auth(
            {CONF_POD_NAME: "TestPod1234", CONF_PASSWORD: "wrong"}
        )
        self.assertEqual(auth_err["errors"]["base"], "invalid_auth")

        # Invalid response shows invalid_response on step 2
        session.get_responses["http://10.0.0.6/"] = _FakeResponse(200)
        session.get_responses["http://10.0.0.6/api/installer-data"] = _FakeResponse(
            200, {"bad": True}
        )
        step2_open = await flow.async_step_user({CONF_HOST: "10.0.0.6"})
        self.assertEqual(step2_open["step_id"], "auth")
        resp_err = await flow.async_step_auth({CONF_POD_NAME: "", CONF_PASSWORD: ""})
        self.assertEqual(resp_err["errors"]["base"], "invalid_response")

        # Reauth flow probes missing pod name and updates password
        reauth_entry = ConfigEntry(
            unique_id="192.168.1.20", data={CONF_HOST: "http://192.168.1.20"}
        )
        flow._reauth_entry = reauth_entry
        session.get_responses["http://192.168.1.20/api/installer-data"] = _FakeResponse(
            200, {"data": {"snapshot": {"P1": 600}}}
        )
        reauth_form = await flow.async_step_reauth(reauth_entry.data)
        self.assertEqual(reauth_form["step_id"], "reauth_confirm")
        reauth_keys = {k.key: k for k in reauth_form["data_schema"].schema}
        self.assertEqual(reauth_keys[CONF_POD_NAME].default, "TestPod1234")
        reauth_pw_field = reauth_form["data_schema"].schema[reauth_keys[CONF_PASSWORD]]
        self.assertIsInstance(reauth_pw_field, TextSelector)
        self.assertEqual(reauth_pw_field.config["type"], TextSelectorType.PASSWORD)
        reauth_res = await flow.async_step_reauth_confirm(
            {CONF_POD_NAME: "TestPod1234", CONF_PASSWORD: "NewPassword!"}
        )
        self.assertEqual(reauth_res["type"], "abort")
        self.assertEqual(reauth_res["reason"], "reauth_successful")
        self.assertEqual(reauth_entry.data[CONF_PASSWORD], "NewPassword!")
        self.assertEqual(reauth_entry.data[CONF_POD_NAME], "TestPod1234")

        # Reconfigure flow: changing host preserves existing password when left blank
        session.get_responses["http://192.168.1.30/"] = _FakeResponse(200)
        session.get_responses["http://192.168.1.30/api/properties"] = _FakeResponse(
            200,
            {
                "data": {
                    "tank": {"primary": {"volume": 100}},
                    "ts": {"soc": {"data": 92}},
                }
            },
        )
        session.get_responses["http://192.168.1.30/api/installer-data"] = (
            _FakeResponse(200, {"data": {"snapshot": {"P1": 600}}})
        )
        entry = ConfigEntry(
            unique_id="192.168.1.20",
            data={
                CONF_HOST: "http://192.168.1.20",
                CONF_POD_NAME: "TestPod1234",
                CONF_PASSWORD: "SavedPassword!",
            },
        )
        flow._reconfigure_entry = entry
        reconf_form = await flow.async_step_reconfigure()
        reconf_keys = {k.key: k for k in reconf_form["data_schema"].schema}
        reconf_pw_field = reconf_form["data_schema"].schema[reconf_keys[CONF_PASSWORD]]
        self.assertIsInstance(reconf_pw_field, TextSelector)
        self.assertEqual(reconf_pw_field.config["type"], TextSelectorType.PASSWORD)
        reconf = await flow.async_step_reconfigure(
            {
                CONF_HOST: "192.168.1.30",
                CONF_POD_NAME: "TestPod1234",
                CONF_PASSWORD: "",
            }
        )
        self.assertEqual(reconf["type"], "abort")
        self.assertEqual(reconf["reason"], "reconfigure_successful")
        self.assertEqual(entry.data[CONF_HOST], "http://192.168.1.30")
        self.assertEqual(entry.data[CONF_PASSWORD], "SavedPassword!")

        # Reconfigure flow: updating password on the same host does not abort as duplicate
        entry_same = ConfigEntry(
            unique_id="192.168.1.20",
            data={CONF_HOST: "http://192.168.1.20", CONF_PASSWORD: "Old"},
        )
        flow._reconfigure_entry = entry_same
        reconf_same = await flow.async_step_reconfigure(
            {
                CONF_HOST: "192.168.1.20",
                CONF_POD_NAME: "TestPod1234",
                CONF_PASSWORD: "Updated",
            }
        )
        self.assertEqual(reconf_same["type"], "abort")
        self.assertEqual(reconf_same["reason"], "reconfigure_successful")
        self.assertEqual(entry_same.data[CONF_PASSWORD], "Updated")

        # Every flow probe/validation used a dedicated DummyCookieJar session and closed it
        created = flow.hass._created_sessions  # type: ignore[attr-defined]
        self.assertGreater(len(created), 0)
        self.assertTrue(
            all(isinstance(c["cookie_jar"], aiohttp.DummyCookieJar) for c in created)
        )
        self.assertEqual(session.close_count, len(created))


if __name__ == "__main__":
    unittest.main()
