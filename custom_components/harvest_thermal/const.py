"""Constants for the Harvest Thermal integration."""

from datetime import timedelta

DOMAIN = "harvest_thermal"
DEFAULT_NAME = "Harvest Thermal"
CONF_POD_NAME = "pod_name"

# Home Assistant Integration Quality Scale best practice for local_polling.
# Users can disable polling and drive custom intervals via homeassistant.update_entity.
DEFAULT_SCAN_INTERVAL = timedelta(seconds=30)

PROPERTIES_REFRESH_INTERVAL = timedelta(hours=1)
CONTROL_STATE_REFRESH_INTERVAL = timedelta(seconds=30)
MIN_INSTALLER_WAIT_SECONDS = 5.0
MAX_INSTALLER_WAIT_SECONDS = 64.0

REQUEST_TIMEOUT = 10  # seconds
LOGIN_TIMEOUT = 30  # seconds (pod password verification can take several seconds)

SOC_VOLUME_FACTOR = 1.84
CHARGING_THRESHOLD_WATTS = 500.0
SUPPLEMENTAL_HEAT_PUMP_THRESHOLD_WATTS = 260.0
CIRCULATION_PUMP_POWER_DIVISOR = 100.0
FORCE_CHARGE_DR_STATE = 4
FORCE_CHARGE_OVERRIDE_DURATION = timedelta(seconds=45)
