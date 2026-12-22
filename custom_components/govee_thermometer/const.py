"""Constants for the Govee Thermometer integration."""

DOMAIN = "govee_thermometer"

# ── Govee OpenAPI v1 ───────────────────────────────────────────────────────
GOVEE_API_BASE       = "https://openapi.api.govee.com/router/api/v1"
GOVEE_API_DEVICES    = f"{GOVEE_API_BASE}/user/devices"
GOVEE_API_STATE      = f"{GOVEE_API_BASE}/device/state"

# Capability instance names returned by the state endpoint
CAP_TEMPERATURE = "sensorTemperature"
CAP_HUMIDITY    = "sensorHumidity"
CAP_ONLINE      = "online"

# Device type the OpenAPI reports for every thermometer / hygrometer
DEVICE_TYPE_THERMOMETER = "devices.types.thermometer"

# ── Temperature unit ──────────────────────────────────────────────────────
# The OpenAPI returns sensorTemperature in °F for thermometers. Confirmed on a
# live account (2026-12-22): H5104 patio = 81.5 and H5109 pool = 86.95 (an
# 87 °C pool is impossible), and neither device's capability carries a unit
# parameter. If Govee ever tags the capability with a unit, that tag wins.
DEFAULT_TEMP_UNIT = "fahrenheit"

# Friendly labels for known SKUs. This table is NOT a filter: any device the
# API reports as a thermometer (or that exposes sensorTemperature) is added,
# and humidity support is read from the device's own capability list.
# has_humidity here is only a fallback for a capability list that is missing.
GOVEE_SENSOR_SKUS: dict[str, dict] = {
    # ── patio / indoor ──────────────────────────────────────────────────
    "H5103": {"label": "WiFi Thermometer Hygrometer H5103", "has_humidity": True},
    "H5179": {"label": "WiFi Thermo-Hygrometer H5179",      "has_humidity": True},
    "H5100": {"label": "Thermo-Hygrometer H5100",           "has_humidity": True},
    "H5101": {"label": "Thermo-Hygrometer H5101",           "has_humidity": True},
    "H5102": {"label": "Thermo-Hygrometer H5102",           "has_humidity": True},
    "H5104": {"label": "Thermo-Hygrometer H5104",           "has_humidity": True},
    # ── pool / water ────────────────────────────────────────────────────
    "H5055": {"label": "GoveeLife WiFi Pool Thermometer P1","has_humidity": False},
    "H5056": {"label": "Pool Thermometer H5056",             "has_humidity": False},
    "H5109": {"label": "WiFi Pool Thermometer H5109",        "has_humidity": False},
}

# Govee can return temperature/humidity multiplied by 100 (e.g. 2560 = 25.60°C)
# Values above this threshold are divided by 100 before use.
SCALE_THRESHOLD = 1000
SCALE_DIVISOR   = 100

# Config-entry / options keys
CONF_API_KEY   = "api_key"

# Polling
SCAN_INTERVAL_SECONDS = 60   # safe for Govee's cloud rate limit
