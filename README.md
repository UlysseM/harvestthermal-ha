# Harvest Thermal for Home Assistant

[![Validate](https://github.com/UlysseM/harvestthermal-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/UlysseM/harvestthermal-ha/actions/workflows/validate.yml)
[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=UlysseM&repository=harvestthermal-ha&category=integration)

A native, HACS-ready Home Assistant custom integration for local Harvest Thermal controllers (`iot_class: local_polling`). This integration exposes the tank's state of charge (along with other metrics) and lets you toggle force charging.

## Disclaimers

This project is **not** affiliated with Harvest Thermal. The Harvest Thermal name and logo belong to Harvest Thermal.

The local API was reverse-engineered manually; the integration code was generated with AI assistance and manually reviewed.

## Installation

### HACS (Custom Repository)
1. In Home Assistant, open **HACS → Integrations → ⋮ → Custom repositories**.
2. Add `https://github.com/UlysseM/harvestthermal-ha` with category **Integration**.
3. Install **Harvest Thermal** and restart Home Assistant.

### Manual
1. Copy `custom_components/harvest_thermal` into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

## Configuration

1. Go to **Settings → Devices & services → Add integration**.
2. Search for **Harvest Thermal**.
3. **Step 1 (Pod address)**: Enter the IP address or hostname of your Harvest Thermal Pod (e.g. `192.168.1.20` or `http://192.168.1.20`).
4. **Step 2 (Pod credentials)**: The **Pod name** is automatically fetched and prefilled from the pod's local web page. Enter the **Password** (the default password is printed on the label underneath the pod, and can be changed by opening the pod's URL in a browser). Older firmware versions without login enabled can leave the password blank.
5. You can change the host, pod name, or password later via the integration's **Reconfigure** menu (and Home Assistant will automatically prompt you to reauthenticate if the pod's password changes).

## Entities

### Enabled by Default (12 entities)

| Platform | Name | Description |
| --- | --- | --- |
| `sensor` | Harvest Thermal *(main sensor)* | Tank state of charge (`0–100%`), `battery` device class |
| `sensor` | SANCO2 heat pump power | CO2 heat pump power draw (`P1`, `W`) |
| `sensor` | Air handler power | Air handler / fan power draw (`P2`, `W`) |
| `sensor` | Supplemental heat pump power | Supplemental heat pump A/C power draw (`P6`, `W`; reports `0` unless `> 260 W`) |
| `sensor` | Circulation pump power | Circulation pump power draw (`P4 / 100`, `W`, converted from centiwatts) |
| `sensor` | Domestic hot water flow | Post-mix DHW flow rate (`gal/min`) |
| `sensor` | Domestic hot water usage | Cumulative DHW usage (`F1`, `gal`, `total_increasing`) |
| `sensor` | Primary tank volume | Tank volume (`gal`), diagnostic entity |
| `sensor` | Thermostat call | Enum (`Error`, `Off`, `AC`, `Cool`, `Fan`, `Heat Stage 1`, `Heat Stage 2`) |
| `binary_sensor` | Tank charging | `on` when `P1 > 500 W` |
| `switch` | Force charging | Reads `DR_STATE == 4`; toggling issues `POST /charge-now` or `POST /charge-now-cancel` |
| `button` | Refresh now | Diagnostic button that bypasses caches and triggers an immediate poll |

### Disabled by Default (`entity_registry_enabled_default: false`, 21 entities)

Enable any of these in Home Assistant under the device's entity settings if needed:

- **Temperatures (`°F`)**: `Mid-tank temperature` (`T4`), `Hot water supply temperature` (`T1`), `Domestic hot water temperature` (`T10`), `Heating return temperature` (`T3`), `Cold water inlet temperature` (`T2`), `SANCO2 cold inlet temperature` (`T5`), `SANCO2 hot outlet temperature` (`T6` / `T6_ESTIMATE`), `Outdoor air temperature` (`T7` / `OUTDOOR_TEMP`).
- **Thermal & Flow**: `Heating output` (`BTU/h`), `Circulation pump flow` (`gal/min`), `Space heating water flow total` (`F2`, `gal`, `total_increasing`), `Tank charge (equivalent gallons)`.
- **HVAC & Diagnostics**: `Operating mode`, `Heating capacity tier` (`Q_TIER`), `Heating capacity` (`Q`), `Heat pump lockout` (`HP_LOCKOUT`), `Space heater active` (`HEATER_STATE`), `Stage 2 heating boost` (`HEATER_BOOST`).
- **Away & Hydro Controls (`/htphysics/control-state`)**: `Away mode` switch (`POST /htphysics/vacation-mode`), `Away mode keeps hot water` switch (`POST /htphysics/away-mode-keeps-hot-water`), `Hydro priority` binary sensor.

## Polling Frequency & Endpoint Optimization

- **Default 30-second coordinator interval**: Follows Home Assistant's Integration Quality Scale recommendation for `local_polling` integrations with `DataUpdateCoordinator(always_update=False)` so unchanged states do not emit redundant state-change events.
- **Smart endpoint caching**:
  - `/api/installer-data` respects `SECONDS_UNTIL_NEXT_UPDATE` (clamped `5s–64s`) and is bypassed on **Refresh now**, control commands, or while the 45s force-charge override is active.
  - `/api/properties` is cached for 1 hour once tank volume is known and `snapshot.SOC` is available from `/api/installer-data`.
  - `/htphysics/control-state` is cached for 30 seconds and treated as optional (HTTP 404 is non-fatal on controllers without it).
- **Custom polling intervals (ADR-0010)**: Home Assistant discourages exposing a custom `scan_interval` option in config/options flows. To poll on a custom schedule, open the integration's **System options**, disable **Enable polling for changes**, and call `homeassistant.update_entity` from an automation (or press **Refresh now**).
- **Optimistic Force-Charging Window (45s)**: Because the Harvest Thermal controller takes up to ~60s to reflect `/charge-now` or `/charge-now-cancel` in `DR_STATE`, toggling **Force charging** immediately updates the switch state in Home Assistant and holds the forced value for up to 45 seconds—clearing early as soon as the controller API catches up, or resetting if you toggle the switch again.
