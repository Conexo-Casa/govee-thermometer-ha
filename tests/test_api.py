"""Tests for the Govee API client."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from unittest.mock import AsyncMock, MagicMock

from custom_components.govee_thermometer.api import (
    GoveeApi, GoveeAuthError, GoveeApiError, _normalise,
)


# ── _normalise ───────────────────────────────────────────────────────────────

def test_normalise_plain_float():
    assert _normalise(25.6) == 25.6

def test_normalise_times100():
    assert _normalise(2560.0) == 25.6

def test_normalise_humidity_plain():
    assert _normalise(80.3) == 80.3

def test_normalise_humidity_scaled():
    assert _normalise(8030.0) == 80.3


# ── async_get_reading ─────────────────────────────────────────────────────────

def _mock_session(json_response: dict, status: int = 200):
    mock_resp = AsyncMock()
    mock_resp.status = status
    mock_resp.json   = AsyncMock(return_value=json_response)
    mock_resp.text   = AsyncMock(return_value="")
    ctx = AsyncMock()
    ctx.__aenter__ = AsyncMock(return_value=mock_resp)
    ctx.__aexit__  = AsyncMock(return_value=False)
    session = MagicMock()
    session.post = MagicMock(return_value=ctx)
    session.get  = MagicMock(return_value=ctx)
    return session


@pytest.mark.asyncio
async def test_get_reading_h5103():
    session = _mock_session({
        "code": 200, "msg": "success",
        "payload": {"capabilities": [
            {"instance": "online",          "state": {"value": True}},
            {"instance": "sensorTemperature","state": {"value": 25.6}},
            {"instance": "sensorHumidity",  "state": {"value": 60.0}},
        ]},
    })
    api = GoveeApi("key", session)
    r = await api.async_get_reading("AA:BB:CC:DD:EE:FF:00:11", "H5103")
    assert r.online is True
    assert r.temperature == 25.6
    assert r.humidity    == 60.0


@pytest.mark.asyncio
async def test_get_reading_scaled():
    session = _mock_session({
        "code": 200, "msg": "success",
        "payload": {"capabilities": [
            {"instance": "online",          "state": {"value": True}},
            {"instance": "sensorTemperature","state": {"value": 2560}},
            {"instance": "sensorHumidity",  "state": {"value": 6000}},
        ]},
    })
    api = GoveeApi("key", session)
    r = await api.async_get_reading("XX", "H5103")
    assert r.temperature == 25.6
    assert r.humidity    == 60.0


@pytest.mark.asyncio
async def test_get_reading_pool_no_humidity():
    """Pool thermometer returns temperature only — humidity stays None."""
    session = _mock_session({
        "code": 200, "msg": "success",
        "payload": {"capabilities": [
            {"instance": "online",           "state": {"value": True}},
            {"instance": "sensorTemperature","state": {"value": 28.5}},
        ]},
    })
    api = GoveeApi("key", session)
    r = await api.async_get_reading("YY", "H5055")
    assert r.temperature == 28.5
    assert r.humidity    is None


@pytest.mark.asyncio
async def test_auth_error_on_401():
    session = _mock_session({}, status=401)
    api = GoveeApi("bad", session)
    with pytest.raises(GoveeAuthError):
        await api.async_get_reading("XX", "H5103")


# ── parse_device (device list) ───────────────────────────────────────────────
# Trimmed from a live /user/devices response (2026-12-22): the H5109 pool
# thermometer was missing from the old SKU allow-list, and neither device tags
# a temperature unit.

from custom_components.govee_thermometer.api import parse_device  # noqa: E402

_POOL_H5109 = {
    "sku": "H5109", "device": "AA:BB:CC:DD:EE:FF:00:01", "deviceName": "Edge Pool Therm",
    "type": "devices.types.thermometer",
    "capabilities": [
        {"type": "devices.capabilities.property", "instance": "sensorTemperature", "parameters": None},
    ],
}
_PATIO_H5104 = {
    "sku": "H5104", "device": "C0:16:C5:35:34:35:18:7B", "deviceName": "Edge Patio Therm",
    "type": "devices.types.thermometer",
    "capabilities": [
        {"type": "devices.capabilities.property", "instance": "sensorTemperature", "parameters": None},
        {"type": "devices.capabilities.property", "instance": "sensorHumidity", "parameters": None},
    ],
}


def test_parse_unknown_sku_pool_is_included():
    d = parse_device(_POOL_H5109)
    assert d is not None
    assert d.name == "Edge Pool Therm"
    assert d.has_humidity is False
    assert d.temp_unit == "fahrenheit"


def test_parse_patio_has_humidity_and_fahrenheit():
    d = parse_device(_PATIO_H5104)
    assert d.has_humidity is True
    assert d.temp_unit == "fahrenheit"


def test_parse_brand_new_sku_by_capability_only():
    dev = dict(_PATIO_H5104, sku="H9999", type="devices.types.other")
    d = parse_device(dev)
    assert d is not None and d.sku == "H9999"


def test_parse_non_thermometer_skipped():
    light = {"sku": "H6008", "device": "11:22", "type": "devices.types.light",
             "capabilities": [{"instance": "powerSwitch"}]}
    assert parse_device(light) is None


def test_parse_celsius_tag_wins():
    dev = {**_PATIO_H5104, "capabilities": [
        {"instance": "sensorTemperature", "parameters": {"unit": "unit.temperature.celsius"}},
    ]}
    assert parse_device(dev).temp_unit == "celsius"


@pytest.mark.asyncio
async def test_list_sensors_returns_both_devices():
    session = _mock_session({"code": 200, "data": [_POOL_H5109, _PATIO_H5104]})
    api = GoveeApi("key", session)
    devs = await api.async_list_sensors()
    assert [d.sku for d in devs] == ["H5109", "H5104"]


@pytest.mark.asyncio
async def test_get_reading_live_values_unchanged():
    # The live state values are already °F and must pass through untouched.
    session = _mock_session({
        "code": 200, "msg": "success",
        "payload": {"capabilities": [
            {"instance": "online",            "state": {"value": True}},
            {"instance": "sensorTemperature", "state": {"value": 86.95}},
        ]},
    })
    r = await GoveeApi("key", session).async_get_reading("AA", "H5109")
    assert r.temperature == 86.95
