"""Async client for the Govee OpenAPI v1."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import aiohttp

from .const import (
    CAP_HUMIDITY,
    CAP_ONLINE,
    CAP_TEMPERATURE,
    DEFAULT_TEMP_UNIT,
    DEVICE_TYPE_THERMOMETER,
    GOVEE_API_DEVICES,
    GOVEE_API_STATE,
    GOVEE_SENSOR_SKUS,
    SCALE_DIVISOR,
    SCALE_THRESHOLD,
)

_LOGGER = logging.getLogger(__name__)


# ── Exceptions ──────────────────────────────────────────────────────────────

class GoveeAuthError(Exception):
    """Invalid or expired API key."""

class GoveeApiError(Exception):
    """Any other API-level error."""


# ── Data classes ────────────────────────────────────────────────────────────

@dataclass
class GoveeDevice:
    device_id: str        # MAC-style identifier, e.g. "AB:CD:EF:01:23:45:67:89"
    sku: str
    name: str
    has_humidity: bool
    temp_unit: str = DEFAULT_TEMP_UNIT   # "fahrenheit" | "celsius"


@dataclass
class GoveeReading:
    online: bool            = False
    temperature: float | None = None   # in the device's temp_unit
    humidity:    float | None = None   # %RH


# ── API client ──────────────────────────────────────────────────────────────

class GoveeApi:
    """Wraps Govee's OpenAPI /router/api/v1 endpoints."""

    def __init__(self, api_key: str, session: aiohttp.ClientSession) -> None:
        self._key     = api_key
        self._session = session

    # ── helpers ─────────────────────────────────────────────────────────

    @property
    def _headers(self) -> dict[str, str]:
        return {"Govee-API-Key": self._key, "Content-Type": "application/json"}

    async def _get(self, url: str) -> dict:
        async with self._session.get(url, headers=self._headers) as r:
            if r.status == 401:
                raise GoveeAuthError("Invalid Govee API key")
            if r.status != 200:
                raise GoveeApiError(f"HTTP {r.status}: {await r.text()}")
            data = await r.json()
            if data.get("code", 200) != 200:
                raise GoveeApiError(f"API error {data.get('code')}: {data.get('msg')}")
            return data

    async def _post(self, url: str, body: dict) -> dict:
        async with self._session.post(url, json=body, headers=self._headers) as r:
            if r.status == 401:
                raise GoveeAuthError("Invalid Govee API key")
            if r.status != 200:
                raise GoveeApiError(f"HTTP {r.status}: {await r.text()}")
            data = await r.json()
            if data.get("code", 200) != 200:
                raise GoveeApiError(f"API error {data.get('code')}: {data.get('msg')}")
            return data

    # ── public API ───────────────────────────────────────────────────────

    async def async_validate_key(self) -> None:
        """Raise GoveeAuthError if the key is invalid."""
        await self._get(GOVEE_API_DEVICES)

    async def async_list_sensors(self) -> list[GoveeDevice]:
        """Return all thermometer/hygrometer devices for this API key."""
        data = await self._get(GOVEE_API_DEVICES)
        devices: list[GoveeDevice] = []
        for dev in data.get("data", []):
            parsed = parse_device(dev)
            if parsed is None:
                _LOGGER.debug(
                    "Skipping non-thermometer Govee device %s (%s)",
                    dev.get("sku"), dev.get("type"),
                )
                continue
            devices.append(parsed)
        return devices

    async def async_get_reading(self, device_id: str, sku: str) -> GoveeReading:
        """Fetch the latest sensor reading for one device."""
        body = {
            "requestId": f"ha-{device_id[-8:].replace(':', '')}",
            "payload":   {"sku": sku, "device": device_id},
        }
        data = await self._post(GOVEE_API_STATE, body)
        caps: list[dict] = data.get("payload", {}).get("capabilities", [])

        reading = GoveeReading()
        for cap in caps:
            instance = cap.get("instance", "")
            value    = cap.get("state", {}).get("value")

            if instance == CAP_ONLINE:
                reading.online = bool(value)
            elif instance == CAP_TEMPERATURE and value is not None:
                reading.temperature = _normalise(float(value))
            elif instance == CAP_HUMIDITY and value is not None:
                reading.humidity = _normalise(float(value))

        return reading


# ── Device-list parsing ─────────────────────────────────────────────────────

def parse_device(dev: dict) -> GoveeDevice | None:
    """Turn one /user/devices entry into a GoveeDevice, or None if it isn't a thermometer.

    A device qualifies when the API types it as a thermometer or when it
    exposes a sensorTemperature capability, so new SKUs work without a code
    change. Humidity support comes from the capability list; the SKU table
    only supplies a friendly label (and a fallback when capabilities are absent).
    """
    sku       = dev.get("sku", "") or ""
    caps      = dev.get("capabilities") or []
    instances = {c.get("instance") for c in caps if isinstance(c, dict)}
    known     = GOVEE_SENSOR_SKUS.get(sku)

    is_thermo = (
        dev.get("type") == DEVICE_TYPE_THERMOMETER
        or CAP_TEMPERATURE in instances
        or (not caps and known is not None)
    )
    if not is_thermo or not dev.get("device"):
        return None

    if caps:
        has_humidity = CAP_HUMIDITY in instances
    else:
        has_humidity = bool(known and known["has_humidity"])

    return GoveeDevice(
        device_id    = dev["device"],
        sku          = sku,
        name         = dev.get("deviceName") or (known["label"] if known else f"Govee {sku}"),
        has_humidity = has_humidity,
        temp_unit    = _temp_unit(caps),
    )


def _temp_unit(caps: list) -> str:
    """Read the temperature unit tag from the capability parameters, if Govee sends one."""
    for cap in caps:
        if not isinstance(cap, dict) or cap.get("instance") != CAP_TEMPERATURE:
            continue
        params = cap.get("parameters") or {}
        unit   = str(params.get("unit", "")).lower() if isinstance(params, dict) else ""
        if "celsius" in unit:
            return "celsius"
        if "fahrenheit" in unit:
            return "fahrenheit"
    return DEFAULT_TEMP_UNIT


def _normalise(value: float) -> float:
    """Divide by 100 if Govee returned the value scaled (e.g. 2560 → 25.60)."""
    if value > SCALE_THRESHOLD:
        return round(value / SCALE_DIVISOR, 2)
    return round(value, 2)
