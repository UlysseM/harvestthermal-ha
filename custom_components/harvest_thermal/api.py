"""Async HTTP client for the Harvest Thermal local controller API."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
import re
import time
from typing import Any
from urllib.parse import urlparse

import aiohttp

from .const import (
    CHARGING_THRESHOLD_WATTS,
    CIRCULATION_PUMP_POWER_DIVISOR,
    CONTROL_STATE_REFRESH_INTERVAL,
    FORCE_CHARGE_DR_STATE,
    LOGIN_TIMEOUT,
    MAX_INSTALLER_WAIT_SECONDS,
    MIN_INSTALLER_WAIT_SECONDS,
    PROPERTIES_REFRESH_INTERVAL,
    REQUEST_TIMEOUT,
    SOC_VOLUME_FACTOR,
    SUPPLEMENTAL_HEAT_PUMP_THRESHOLD_WATTS,
)

_META_POD_NAME_RE = re.compile(
    r'<meta\s+[^>]*name=["\']pod-name["\'][^>]*content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)
_INPUT_USERNAME_RE = re.compile(
    r'<input\s+[^>]*name=["\']username["\'][^>]*value=["\']([^"\']+)["\']',
    re.IGNORECASE,
)
_SESSION_COOKIE_RE = re.compile(r"(?:^|,\s*)ia_session=([^;,\s]+)")

THERMOSTAT_CALL_OPTIONS: tuple[str, ...] = (
    "Error",
    "Off",
    "AC",
    "Cool",
    "Fan",
    "Heat Stage 1",
    "Heat Stage 2",
)


class HarvestApiError(Exception):
    """Base exception for Harvest Thermal API errors."""


class HarvestConnectionError(HarvestApiError):
    """Raised when communicating with the Harvest Thermal controller fails."""


class _HttpStatusError(HarvestConnectionError):
    """Internal connection error preserving HTTP status code."""

    def __init__(self, status: int, path: str) -> None:
        super().__init__(f"HTTP {status} from {path}")
        self.status = status


class HarvestInvalidResponseError(HarvestApiError):
    """Raised when the Harvest Thermal controller returns an unexpected payload."""


class HarvestAuthError(HarvestApiError):
    """Raised when authentication with the Harvest Thermal controller fails."""


@dataclass(frozen=True, slots=True)
class ProbeResult:
    """Result of probing a Harvest Thermal controller root page."""

    auth_required: bool
    pod_name: str | None


def extract_pod_name(html: str) -> str | None:
    """Extract the prefilled pod name from the Harvest controller HTML."""
    for pattern in (_META_POD_NAME_RE, _INPUT_USERNAME_RE):
        match = pattern.search(html)
        if match:
            name = match.group(1).strip()
            if name:
                return name
    return None


def _extract_session_cookie(response: Any) -> str | None:
    """Extract the ia_session cookie value from an aiohttp response."""
    cookies = getattr(response, "cookies", None)
    if cookies and "ia_session" in cookies:
        morsel = cookies["ia_session"]
        val = getattr(morsel, "value", morsel)
        if isinstance(val, str) and val:
            return val

    headers = getattr(response, "headers", None)
    if headers:
        getall = getattr(headers, "getall", None)
        raw_values = getall("Set-Cookie", []) if callable(getall) else [headers.get("Set-Cookie", "")]
        for raw in raw_values:
            if not isinstance(raw, str):
                continue
            match = _SESSION_COOKIE_RE.search(raw)
            if match:
                return match.group(1)
    return None


@dataclass(frozen=True, slots=True)
class HarvestData:
    """Snapshot of polled Harvest Thermal values."""

    tank_volume: float
    raw_soc: float
    soc_percent: float
    power_watts: float
    charging: bool
    force_charging: bool

    # Power sensors
    air_handler_power: float | None = None
    supplemental_heat_pump_power: float | None = None
    circulation_pump_power: float | None = None

    # Temperature sensors (deg F)
    temp_mid_tank: float | None = None
    temp_hot_supply: float | None = None
    temp_dhw_supply: float | None = None
    temp_heating_return: float | None = None
    temp_cold_main: float | None = None
    temp_sanco2_in: float | None = None
    temp_sanco2_out: float | None = None
    temp_outdoor: float | None = None

    # Flow, usage & thermal output
    dhw_flow_gpm: float | None = None
    dhw_total_gal: float | None = None
    circulation_pump_flow_gpm: float | None = None
    heating_flow_total_gal: float | None = None
    heater_output_btuh: float | None = None

    # HVAC & system status
    thermostat_call: str | None = None
    operating_mode: str | None = None
    heating_tier: str | None = None
    heating_capacity: float | None = None
    hp_lockout: bool | None = None
    heater_active: bool | None = None
    heater_boost: bool | None = None

    # Control state (/htphysics/control-state)
    away_mode: bool | None = None
    away_keeps_hot_water: bool | None = None
    hydro_priority: bool | None = None


def normalize_base_url(host: str) -> str:
    """Normalize a host/IP or URL string into a base HTTP URL."""
    raw = host.strip()
    if not raw:
        raise ValueError("Host cannot be empty")
    if "://" not in raw:
        raw = f"http://{raw}"
    parsed = urlparse(raw)
    if not parsed.hostname:
        raise ValueError(f"Invalid host: {host!r}")
    return raw.rstrip("/")


def normalize_host_id(host: str) -> str:
    """Return a canonical host[:port] identifier for config entry uniqueness."""
    parsed = urlparse(normalize_base_url(host))
    return parsed.netloc.lower()


def compute_soc_percent(
    raw_soc: float, volume: float, multiplier: float = SOC_VOLUME_FACTOR
) -> float:
    """Compute tank state of charge as a 0-100 percentage."""
    if volume <= 0 or multiplier <= 0:
        return 0.0
    return (raw_soc / (volume * multiplier)) * 100.0


def is_charging(power_watts: float) -> bool:
    """Return True when heat pump power draw exceeds the charging threshold."""
    return power_watts > CHARGING_THRESHOLD_WATTS


def normalize_supplemental_heat_pump_power(watts: float) -> float:
    """Filter out standby rounding noise from P6, returning 0 unless above 260W."""
    return watts if watts > SUPPLEMENTAL_HEAT_PUMP_THRESHOLD_WATTS else 0.0


def convert_centiwatts_to_watts(centiwatts: float) -> float:
    """Convert a P4 centiwatt reading into watts."""
    return round(centiwatts / CIRCULATION_PUMP_POWER_DIVISOR, 2)


def is_force_charging(dr_state: int | None) -> bool:
    """Return True when snapshot.DR_STATE indicates force charging mode."""
    return dr_state == FORCE_CHARGE_DR_STATE


def compute_dhw_flow_gpm(
    df1: float, t1: float | None, t2: float | None, t10: float | None
) -> float | None:
    """Compute post-mix domestic hot water flow rate in GPM."""
    if df1 < 0 or df1 > 64:
        return None
    if t1 is None or t2 is None:
        return round(df1, 2)
    t10_val = t10 if t10 is not None else min(t1, 125.0)
    denom = t10_val - t2
    if denom <= 0:
        return round(df1, 2)
    return round(df1 * (t1 - t2) / denom, 2)


def compute_circ_pump_flow_gpm(df2: float) -> float | None:
    """Convert DF2 into circulation pump flow rate in GPM."""
    if df2 < 0 or df2 > 64:
        return None
    return round((df2 / 64.0) * 60.0, 2)


def compute_heater_output_btuh(df2: float, t1: float, t3: float) -> float | None:
    """Compute live space heating thermal output in BTU/h."""
    value = ((df2 * (t1 - t3) * 60.0) / 64.0) * 8.34 * 60.0
    if value < 0 or value > 50000:
        return None
    return float(round(value))


def format_thermostat_call(
    call: int, mapping: dict[str, Any] | None, heater_boost: bool
) -> str | None:
    """Map snapshot.CALL and HEATER_BOOST into a readable HVAC call label."""
    raw = ""
    if isinstance(mapping, dict):
        mapped = mapping.get(str(call))
        if isinstance(mapped, str):
            raw = mapped.strip()
    if not raw:
        defaults = {
            0: "ERROR",
            1: "OFF",
            2: "AC",
            3: "COOL",
            4: "FAN",
            5: "HEAT",
        }
        raw = defaults.get(call, "")
    if not raw:
        return None

    upper = raw.upper()
    if upper == "HEAT":
        return "Heat Stage 2" if heater_boost else "Heat Stage 1"
    if upper == "AC":
        return "AC"
    if upper == "OFF":
        return "Off"
    if upper == "COOL":
        return "Cool"
    if upper == "FAN":
        return "Fan"
    if upper == "ERROR":
        return "Error"
    return raw[:1].upper() + raw[1:].lower()


def format_operating_mode(mode: int) -> str | None:
    """Map operating mode integer codes into readable labels."""
    return {
        0: "Basic",
        1: "Heater Basic",
        2: "Heat Pump Basic",
        3: "Automatic",
        4: "Manual",
    }.get(mode)


def _as_float(value: Any, field_name: str) -> float:
    """Convert an API numeric field to float, rejecting booleans and non-numbers."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise HarvestInvalidResponseError(
            f"Invalid or missing numeric field: {field_name}"
        )
    return float(value)


def _as_optional_float(value: Any) -> float | None:
    """Convert an optional API numeric field to float, or return None."""
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _as_optional_int(value: Any, field_name: str) -> int | None:
    """Convert an optional API integer field to int."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise HarvestInvalidResponseError(f"Invalid integer field: {field_name}")
    return int(value)


def _as_optional_bool(value: Any) -> bool | None:
    """Return bool if value is a bool, else None."""
    return value if isinstance(value, bool) else None


def _as_optional_str(value: Any) -> str | None:
    """Return stripped non-empty string if value is a string, else None."""
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


class HarvestApiClient:
    """Async client for polling and controlling a Harvest Thermal controller."""

    def __init__(
        self,
        host: str,
        session: aiohttp.ClientSession,
        *,
        password: str | None = None,
        pod_name: str | None = None,
        now_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        """Initialize the client with a host/URL and dedicated aiohttp session."""
        self._base_url = normalize_base_url(host)
        self._session = session
        self._password = password or None
        self._pod_name = (pod_name or "").strip() or None
        self._session_cookie: str | None = None
        self._now = now_fn

        self._cached_volume: float | None = None
        self._cached_soc_multiplier: float = SOC_VOLUME_FACTOR
        self._properties_fetched_at: float | None = None

        self._cached_installer: dict[str, Any] | None = None
        self._next_installer_poll_at: float = 0.0
        self._installer_bypass_once: bool = False

        self._cached_control: dict[str, bool | None] | None = None
        self._control_fetched_at: float | None = None
        self._control_ever_supported: bool = False

    @property
    def base_url(self) -> str:
        """Return the normalized base URL."""
        return self._base_url

    async def async_close(self) -> None:
        """Close the dedicated aiohttp session."""
        await self._session.close()

    @property
    def cached_volume(self) -> float | None:
        """Return the cached tank volume if known."""
        return self._cached_volume

    def invalidate_cache(self) -> None:
        """Force the next poll to bypass installer-data and control-state caches."""
        self._next_installer_poll_at = 0.0
        self._installer_bypass_once = True
        self._control_fetched_at = None

    def _auth_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        """Build request headers, attaching the ia_session cookie when present."""
        headers = dict(extra) if extra else {}
        if self._session_cookie:
            headers["Cookie"] = f"ia_session={self._session_cookie}"
        return headers

    async def async_probe(self) -> ProbeResult:
        """Probe GET / to check reachability, auth requirement, and prefilled pod name."""
        url = f"{self._base_url}/"
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                async with self._session.get(url) as response:
                    headers = getattr(response, "headers", {}) or {}
                    auth_required = (
                        response.status == 401
                        or str(headers.get("X-Harvest-Login", "")).lower() == "required"
                    )
                    if response.status >= 400 and not auth_required:
                        raise _HttpStatusError(response.status, "/")
                    html = await response.text()
        except HarvestApiError:
            raise
        except (TimeoutError, aiohttp.ClientError) as err:
            raise HarvestConnectionError(f"Request to / failed: {err}") from err

        return ProbeResult(
            auth_required=auth_required,
            pod_name=extract_pod_name(html),
        )

    async def async_login(self) -> None:
        """Authenticate via POST /login and store the returned ia_session cookie."""
        if not self._password:
            raise HarvestAuthError("Password is required to authenticate with Harvest Pod")

        form_data: dict[str, str] = {
            "password": self._password,
            "next": "/",
        }
        if self._pod_name:
            form_data["username"] = self._pod_name

        url = f"{self._base_url}/login"
        try:
            async with asyncio.timeout(LOGIN_TIMEOUT):
                async with self._session.post(
                    url, data=form_data, allow_redirects=False
                ) as response:
                    cookie = _extract_session_cookie(response)
                    if response.status in (200, 302, 303) and cookie:
                        self._session_cookie = cookie
                        return
                    if response.status in (401, 403):
                        raise HarvestAuthError("Invalid pod name or password")
                    if response.status >= 400:
                        raise _HttpStatusError(response.status, "POST /login")
                    raise HarvestAuthError("Login did not return a session cookie")
        except HarvestApiError:
            raise
        except (TimeoutError, aiohttp.ClientError) as err:
            raise HarvestConnectionError(f"POST /login failed: {err}") from err

    async def async_get_data(self) -> HarvestData:
        """Fetch sensor and control data, caching slow-changing endpoints when safe."""
        now = self._now()

        inst = await self._async_get_installer_data(now)

        props_fresh = (
            self._cached_volume is not None
            and self._cached_volume > 0
            and self._properties_fetched_at is not None
            and (now - self._properties_fetched_at)
            < PROPERTIES_REFRESH_INTERVAL.total_seconds()
        )
        if props_fresh and inst["raw_soc"] is not None:
            tank_volume = self._cached_volume
            assert tank_volume is not None
            raw_soc = float(inst["raw_soc"])
            multiplier = self._cached_soc_multiplier
        else:
            properties = await self._async_get_json("/api/properties")
            tank_volume, raw_soc, multiplier = self._parse_properties(properties, now)

        ctrl = await self._async_get_control_state(now)

        return HarvestData(
            tank_volume=tank_volume,
            raw_soc=raw_soc,
            soc_percent=compute_soc_percent(raw_soc, tank_volume, multiplier),
            power_watts=inst["power_watts"],
            charging=inst["charging"],
            force_charging=inst["force_charging"],
            air_handler_power=inst["air_handler_power"],
            supplemental_heat_pump_power=inst["supplemental_heat_pump_power"],
            circulation_pump_power=inst["circulation_pump_power"],
            temp_mid_tank=inst["temp_mid_tank"],
            temp_hot_supply=inst["temp_hot_supply"],
            temp_dhw_supply=inst["temp_dhw_supply"],
            temp_heating_return=inst["temp_heating_return"],
            temp_cold_main=inst["temp_cold_main"],
            temp_sanco2_in=inst["temp_sanco2_in"],
            temp_sanco2_out=inst["temp_sanco2_out"],
            temp_outdoor=inst["temp_outdoor"],
            dhw_flow_gpm=inst["dhw_flow_gpm"],
            dhw_total_gal=inst["dhw_total_gal"],
            circulation_pump_flow_gpm=inst["circulation_pump_flow_gpm"],
            heating_flow_total_gal=inst["heating_flow_total_gal"],
            heater_output_btuh=inst["heater_output_btuh"],
            thermostat_call=inst["thermostat_call"],
            operating_mode=inst["operating_mode"],
            heating_tier=inst["heating_tier"],
            heating_capacity=inst["heating_capacity"],
            hp_lockout=inst["hp_lockout"],
            heater_active=inst["heater_active"],
            heater_boost=inst["heater_boost"],
            away_mode=ctrl["away_mode"] if ctrl is not None else None,
            away_keeps_hot_water=(
                ctrl["away_keeps_hot_water"] if ctrl is not None else None
            ),
            hydro_priority=ctrl["hydro_priority"] if ctrl is not None else None,
        )

    async def async_start_force_charge(self) -> None:
        """Issue POST /charge-now to start force charging."""
        await self._async_post("/charge-now")
        self.invalidate_cache()

    async def async_stop_force_charge(self) -> None:
        """Issue POST /charge-now-cancel to stop force charging."""
        await self._async_post("/charge-now-cancel")
        self.invalidate_cache()

    async def async_set_away_mode(self, enabled: bool) -> None:
        """Issue POST /htphysics/vacation-mode to enable or disable away mode."""
        await self._async_post(
            "/htphysics/vacation-mode",
            json_body={"vacationMode": enabled, "startTime": None, "endTime": None},
        )
        self.invalidate_cache()

    async def async_set_away_keeps_hot_water(self, enabled: bool) -> None:
        """Issue POST /htphysics/away-mode-keeps-hot-water."""
        await self._async_post(
            "/htphysics/away-mode-keeps-hot-water",
            json_body={"enabled": enabled},
        )
        self.invalidate_cache()

    async def _async_get_installer_data(self, now: float) -> dict[str, Any]:
        """Fetch /api/installer-data or reuse cached data within SECONDS_UNTIL_NEXT_UPDATE."""
        if (
            self._cached_installer is not None
            and not self._installer_bypass_once
            and self._next_installer_poll_at > 0.0
            and now < self._next_installer_poll_at
        ):
            return self._cached_installer

        payload = await self._async_get_json("/api/installer-data")
        parsed, wait_seconds = self._parse_installer_data(payload)
        self._cached_installer = parsed
        self._installer_bypass_once = False
        if wait_seconds > 0.0:
            self._next_installer_poll_at = now + wait_seconds
        else:
            self._next_installer_poll_at = 0.0
        return parsed

    async def _async_get_control_state(
        self, now: float
    ) -> dict[str, bool | None] | None:
        """Fetch /htphysics/control-state with 30s caching; treat 404 as unsupported."""
        if (
            self._control_fetched_at is not None
            and (now - self._control_fetched_at)
            < CONTROL_STATE_REFRESH_INTERVAL.total_seconds()
        ):
            return self._cached_control

        try:
            payload = await self._async_get_json("/htphysics/control-state")
        except HarvestAuthError:
            raise
        except _HttpStatusError as err:
            if err.status == 404:
                self._cached_control = None
                self._control_fetched_at = now
                return None
            if self._control_ever_supported:
                raise
            return None
        except HarvestApiError:
            if self._control_ever_supported:
                raise
            return None

        parsed = self._parse_control_state(payload)
        self._cached_control = parsed
        self._control_fetched_at = now
        self._control_ever_supported = True
        return parsed

    def _parse_properties(
        self, payload: dict[str, Any], now: float
    ) -> tuple[float, float, float]:
        """Parse tank volume (with caching), soc_multiplier, and raw SOC from /api/properties."""
        data = payload.get("data")
        if not isinstance(data, dict):
            raise HarvestInvalidResponseError(
                "Missing 'data' object in /api/properties"
            )

        tank = data.get("tank")
        primary = tank.get("primary") if isinstance(tank, dict) else None
        secondary = tank.get("secondary") if isinstance(tank, dict) else None
        raw_volume = primary.get("volume") if isinstance(primary, dict) else None
        raw_sec_volume = (
            secondary.get("volume") if isinstance(secondary, dict) else None
        )
        raw_mult = tank.get("soc_multiplier") if isinstance(tank, dict) else None

        multiplier = SOC_VOLUME_FACTOR
        if raw_mult is not None:
            parsed_mult = _as_float(raw_mult, "data.tank.soc_multiplier")
            if parsed_mult > 0:
                multiplier = parsed_mult

        volume: float | None = None
        if raw_volume is not None:
            parsed_volume = _as_float(raw_volume, "data.tank.primary.volume")
            if parsed_volume > 0:
                volume = parsed_volume
                if raw_sec_volume is not None:
                    sec_vol = _as_optional_float(raw_sec_volume)
                    if sec_vol is not None and sec_vol > 0:
                        volume += sec_vol
                self._cached_volume = volume
                self._cached_soc_multiplier = multiplier
                self._properties_fetched_at = now

        if volume is None:
            if self._cached_volume is None or self._cached_volume <= 0:
                raise HarvestInvalidResponseError(
                    "Missing positive data.tank.primary.volume and no cached volume available"
                )
            volume = self._cached_volume
            self._cached_soc_multiplier = multiplier
            self._properties_fetched_at = now

        ts = data.get("ts")
        soc = ts.get("soc") if isinstance(ts, dict) else None
        raw_soc_val = soc.get("data") if isinstance(soc, dict) else None
        raw_soc = _as_float(raw_soc_val, "data.ts.soc.data")

        return volume, raw_soc, multiplier

    def _parse_installer_data(
        self, payload: dict[str, Any]
    ) -> tuple[dict[str, Any], float]:
        """Parse /api/installer-data snapshot metrics and next update wait seconds."""
        data = payload.get("data")
        if not isinstance(data, dict):
            raise HarvestInvalidResponseError(
                "Missing 'data' object in /api/installer-data"
            )

        snapshot = data.get("snapshot")
        if not isinstance(snapshot, dict):
            raise HarvestInvalidResponseError(
                "Missing 'data.snapshot' object in /api/installer-data"
            )

        power_watts = _as_float(snapshot.get("P1"), "data.snapshot.P1")
        dr_state = _as_optional_int(
            snapshot.get("DR_STATE"), "data.snapshot.DR_STATE"
        )

        t1 = _as_optional_float(snapshot.get("T1"))
        t2 = _as_optional_float(snapshot.get("T2"))
        t3 = _as_optional_float(snapshot.get("T3"))
        t10 = _as_optional_float(snapshot.get("T10"))
        t6 = _as_optional_float(snapshot.get("T6"))
        if t6 is None:
            t6 = _as_optional_float(snapshot.get("T6_ESTIMATE"))
        t7 = _as_optional_float(snapshot.get("T7"))
        if t7 is None:
            t7 = _as_optional_float(snapshot.get("OUTDOOR_TEMP"))

        df1 = _as_optional_float(snapshot.get("DF1"))
        df2 = _as_optional_float(snapshot.get("DF2"))
        dhw_flow = (
            compute_dhw_flow_gpm(df1, t1, t2, t10) if df1 is not None else None
        )
        circ_flow = compute_circ_pump_flow_gpm(df2) if df2 is not None else None
        heater_output = (
            compute_heater_output_btuh(df2, t1, t3)
            if df2 is not None and t1 is not None and t3 is not None
            else None
        )

        call_int = _as_optional_int(snapshot.get("CALL"), "data.snapshot.CALL")
        heater_boost = _as_optional_bool(snapshot.get("HEATER_BOOST"))
        mapping = data.get("thermostat_call_mapping")
        thermostat_call = (
            format_thermostat_call(
                call_int, mapping, bool(heater_boost)
            )
            if call_int is not None
            else None
        )

        actual_data = data.get("actual_data")
        actual_mode = (
            actual_data.get("mode") if isinstance(actual_data, dict) else None
        )
        mode_int = _as_optional_int(
            snapshot.get("MODE") if snapshot.get("MODE") is not None else actual_mode,
            "data.snapshot.MODE",
        )
        operating_mode = (
            format_operating_mode(mode_int) if mode_int is not None else None
        )

        heater_state = _as_optional_int(
            snapshot.get("HEATER_STATE"), "data.snapshot.HEATER_STATE"
        )
        heater_active = (heater_state != 0) if heater_state is not None else None

        wait_seconds = 0.0
        raw_wait = _as_optional_float(snapshot.get("SECONDS_UNTIL_NEXT_UPDATE"))
        if raw_wait is not None and raw_wait > 0.0:
            wait_seconds = max(
                MIN_INSTALLER_WAIT_SECONDS, min(MAX_INSTALLER_WAIT_SECONDS, raw_wait)
            )

        raw_supplemental_power = _as_optional_float(snapshot.get("P6"))
        supplemental_power = (
            normalize_supplemental_heat_pump_power(raw_supplemental_power)
            if raw_supplemental_power is not None
            else None
        )

        raw_circulation_power = _as_optional_float(snapshot.get("P4"))
        circulation_power = (
            convert_centiwatts_to_watts(raw_circulation_power)
            if raw_circulation_power is not None
            else None
        )

        parsed = {
            "power_watts": power_watts,
            "charging": is_charging(power_watts),
            "force_charging": is_force_charging(dr_state),
            "raw_soc": _as_optional_float(snapshot.get("SOC")),
            "air_handler_power": _as_optional_float(snapshot.get("P2")),
            "supplemental_heat_pump_power": supplemental_power,
            "circulation_pump_power": circulation_power,
            "temp_mid_tank": _as_optional_float(snapshot.get("T4")),
            "temp_hot_supply": t1,
            "temp_dhw_supply": t10,
            "temp_heating_return": t3,
            "temp_cold_main": t2,
            "temp_sanco2_in": _as_optional_float(snapshot.get("T5")),
            "temp_sanco2_out": t6,
            "temp_outdoor": t7,
            "dhw_flow_gpm": dhw_flow,
            "dhw_total_gal": _as_optional_float(snapshot.get("F1")),
            "circulation_pump_flow_gpm": circ_flow,
            "heating_flow_total_gal": _as_optional_float(snapshot.get("F2")),
            "heater_output_btuh": heater_output,
            "thermostat_call": thermostat_call,
            "operating_mode": operating_mode,
            "heating_tier": _as_optional_str(snapshot.get("Q_TIER")),
            "heating_capacity": _as_optional_float(snapshot.get("Q")),
            "hp_lockout": _as_optional_bool(snapshot.get("HP_LOCKOUT")),
            "heater_active": heater_active,
            "heater_boost": heater_boost,
        }
        return parsed, wait_seconds

    def _parse_control_state(
        self, payload: dict[str, Any]
    ) -> dict[str, bool | None]:
        """Parse /htphysics/control-state fields."""
        data = payload.get("data")
        if not isinstance(data, dict):
            raise HarvestInvalidResponseError(
                "Missing 'data' object in /htphysics/control-state"
            )
        vacation = data.get("vacation")
        keeps_hw = data.get("keepsHotWater")
        hydro = data.get("hydroPriority")
        return {
            "away_mode": (
                _as_optional_bool(vacation.get("active"))
                if isinstance(vacation, dict)
                else None
            ),
            "away_keeps_hot_water": (
                _as_optional_bool(keeps_hw.get("enabled"))
                if isinstance(keeps_hw, dict)
                else None
            ),
            "hydro_priority": (
                _as_optional_bool(hydro.get("enabled"))
                if isinstance(hydro, dict)
                else None
            ),
        }

    async def _async_get_json(
        self, path: str, *, _retry_auth: bool = True
    ) -> dict[str, Any]:
        """Perform an HTTP GET and return the decoded JSON object."""
        url = f"{self._base_url}{path}"
        headers = self._auth_headers({"Accept": "application/json"})
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                async with self._session.get(url, headers=headers) as response:
                    if response.status == 401:
                        if _retry_auth and self._password:
                            self._session_cookie = None
                            await self.async_login()
                            return await self._async_get_json(path, _retry_auth=False)
                        raise HarvestAuthError(f"Authentication required for {path}")
                    if response.status >= 400:
                        raise _HttpStatusError(response.status, path)
                    payload = await response.json(content_type=None)
        except HarvestApiError:
            raise
        except (TimeoutError, aiohttp.ClientError) as err:
            raise HarvestConnectionError(f"Request to {path} failed: {err}") from err
        except (ValueError, TypeError) as err:
            raise HarvestInvalidResponseError(
                f"Invalid JSON from {path}: {err}"
            ) from err

        if not isinstance(payload, dict):
            raise HarvestInvalidResponseError(
                f"Expected JSON object from {path}, got {type(payload).__name__}"
            )
        return payload

    async def _async_post(
        self,
        path: str,
        json_body: dict[str, Any] | None = None,
        *,
        _retry_auth: bool = True,
    ) -> None:
        """Perform an HTTP POST with timeout and status validation."""
        url = f"{self._base_url}{path}"
        headers = self._auth_headers()
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                kwargs: dict[str, Any] = {}
                if json_body is not None:
                    kwargs["json"] = json_body
                if headers:
                    kwargs["headers"] = headers
                async with self._session.post(url, **kwargs) as response:
                    if response.status == 401:
                        if _retry_auth and self._password:
                            self._session_cookie = None
                            await self.async_login()
                            await self._async_post(
                                path, json_body=json_body, _retry_auth=False
                            )
                            return
                        raise HarvestAuthError(f"Authentication required for POST {path}")
                    if response.status >= 400:
                        raise _HttpStatusError(response.status, f"POST {path}")
        except HarvestApiError:
            raise
        except (TimeoutError, aiohttp.ClientError) as err:
            raise HarvestConnectionError(f"POST {path} failed: {err}") from err
