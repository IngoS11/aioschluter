"""Tests for aioschluter package."""

import json
import re
from datetime import date, datetime, timezone

import pytest
from aiohttp import ClientSession
from aioresponses import CallbackResult, aioresponses

from aioschluter import InvalidSessionIdError, InvalidUserPasswordError, SchluterApi
from aioschluter.const import (
    API_GET_ENERGY_USAGE_URL,
    API_SET_THERMOSTAT_URL,
    MAX_ENERGY_HISTORY_DAYS,
    REGULATION_MODE_MANUAL,
    REGULATION_MODE_SCHEDULE,
    REGULATION_MODE_TEMPORARY_MANUAL,
)

VALID_USERNAME = "valid_user@someplace.org"
INVALID_USERNAME = "invalid_user@someplace.org"
VALID_PASSWORD = "somevalidpassword"
INVALID_PASSWORD = "someinvalidpassword"


@pytest.mark.asyncio
async def test_valid_user():
    """Test with valid username."""
    with open("tests/fixtures/valid_user_data.json", encoding="utf-8") as file:
        logon_data = json.load(file)

    websession = ClientSession()
    sessionid = None

    with aioresponses() as session_mock:
        # pylint:disable=line-too-long
        session_mock.post(
            "https://ditra-heat-e-wifi.schluter.com/api/authenticate/user",
            payload=logon_data,
        )
        schluter = SchluterApi(websession)
        try:
            sessionid = await schluter.async_get_sessionid(
                VALID_USERNAME, VALID_PASSWORD
            )
        except InvalidUserPasswordError as ex:
            assert False, f"Raised InvalidUserPasswordError exception {ex}"

    await websession.close()
    assert sessionid == "85j7W9xNTku1bqDb4SCnPA"
    assert schluter.sessionid == "85j7W9xNTku1bqDb4SCnPA"
    assert isinstance(schluter.sessionid_timestamp, datetime)
    assert schluter.sessionid_timestamp.tzinfo == timezone.utc


@pytest.mark.asyncio
async def test_invalid_user():
    """Test with invalid username."""
    with open("tests/fixtures/invalid_user_data.json", encoding="utf-8") as file:
        logon_data = json.load(file)

    websession = ClientSession()
    sessionid = None

    with aioresponses() as session_mock:
        # pylint:disable=line-too-long
        session_mock.post(
            "https://ditra-heat-e-wifi.schluter.com/api/authenticate/user",
            payload=logon_data,
        )
        schluter = SchluterApi(websession)
        try:
            sessionid = await schluter.async_get_sessionid(
                INVALID_USERNAME, INVALID_PASSWORD
            )
        except InvalidUserPasswordError as ex:
            assert True, f"Raised InvalidUserPasswordError exception {ex}"

    await websession.close()
    assert schluter.sessionid is None
    assert sessionid is None


@pytest.mark.asyncio
async def test_invalid_password():
    """Test with valid user and invalid password."""
    with open("tests/fixtures/invalid_password_data.json", encoding="utf-8") as file:
        logon_data = json.load(file)

    websession = ClientSession()
    sessionid = None

    with aioresponses() as session_mock:
        # pylint:disable=line-too-long
        session_mock.post(
            "https://ditra-heat-e-wifi.schluter.com/api/authenticate/user",
            payload=logon_data,
        )
        schluter = SchluterApi(websession)
        try:
            sessionid = await schluter.async_get_sessionid(
                VALID_USERNAME, INVALID_PASSWORD
            )
        except InvalidUserPasswordError as ex:
            assert True, f"Raised InvalidUserPasswordError exception {ex}"

    await websession.close()
    assert schluter.sessionid is None
    assert sessionid is None


@pytest.mark.asyncio
async def test_get_current_thermostats():
    """Test valid current thermostat data."""
    with open("tests/fixtures/thermostats_data.json", encoding="utf-8") as file:
        thermostat_data = json.load(file)

    websession = ClientSession()
    thermostats = {}
    sessionid = "abcd12345456"

    with aioresponses() as session_mock:
        # pylint:disable=line-too-long
        session_mock.get(
            f"https://ditra-heat-e-wifi.schluter.com/api/thermostats?sessionId={sessionid}",  # noqa: E501
            payload=thermostat_data,
        )
        schluter = SchluterApi(websession)
        try:
            thermostats = await schluter.async_get_current_thermostats(sessionid)
        except InvalidSessionIdError as ex:
            assert False, f"Raised InvalidSessionIdError exception {ex}"

    await websession.close()
    assert thermostats["1084135"].name == "Bathroom"
    assert thermostats["1084135"].regulation_mode == REGULATION_MODE_SCHEDULE
    assert thermostats["1084135"].is_early_start_of_heating is False


def unauthorized_callback(url, **kwargs):
    """Simulate UNAUTHRIZE(401) status code."""
    # pylint: disable=unused-argument
    return CallbackResult(status=401)


@pytest.mark.asyncio
async def test_get_current_thermostats_with_wrong_sessionid():
    """Test invalid call to current thermostat data."""
    with open("tests/fixtures/thermostats_data.json", encoding="utf-8") as file:
        thermostat_data = json.load(file)

    websession = ClientSession()
    sessionid = "abcd12345456"

    with aioresponses() as session_mock:
        # pylint:disable=line-too-long
        session_mock.get(
            f"https://ditra-heat-e-wifi.schluter.com/api/thermostats?sessionId={sessionid}",  # noqa: E501
            payload=thermostat_data,
            callback=unauthorized_callback,
        )
        schluter = SchluterApi(websession)
        try:
            await schluter.async_get_current_thermostats(sessionid)
        except InvalidSessionIdError as ex:
            assert True, f"Raised InvalidSessionIdError exception {ex}"

    await websession.close()


@pytest.mark.asyncio
async def test_get_energy_usage_for_explicit_date():
    """Test energy usage request parameters and preserve returned records."""
    sessionid = "test-session"
    serialnumber = "123456"
    response_data = {
        "EnergyUsage": [{"Date": "15/02/2025", "Usage": [{"EnergyKWattHour": 0.25}]}]
    }

    async with ClientSession() as websession:
        schluter = SchluterApi(websession)
        with aioresponses() as session_mock:

            def callback(url, **_kwargs):
                assert url.query == {
                    "sessionId": sessionid,
                    "serialnumber": serialnumber,
                    "view": "day",
                    "date": "15/02/2025",
                    "history": "6",
                    "calc": "false",
                    "weekstart": "monday",
                }
                return CallbackResult(payload=response_data)

            session_mock.get(
                re.compile(f"^{re.escape(API_GET_ENERGY_USAGE_URL)}"),
                callback=callback,
            )

            assert (
                await schluter.async_get_energy_usage(
                    sessionid, serialnumber, date(2025, 2, 15), history_days=6
                )
                == response_data["EnergyUsage"]
            )


@pytest.mark.asyncio
@pytest.mark.parametrize("history_days", [-1, MAX_ENERGY_HISTORY_DAYS + 1, True])
async def test_get_energy_usage_rejects_invalid_history(history_days):
    """Test invalid energy history limits are rejected before making a request."""
    async with ClientSession() as websession:
        schluter = SchluterApi(websession)

        with pytest.raises(ValueError, match="history_days"):
            await schluter.async_get_energy_usage(
                "test-session", "123456", date(2025, 2, 15), history_days
            )


@pytest.mark.asyncio
async def test_get_energy_usage_rejects_datetime():
    """Test energy usage requires a date without a time or timezone assumption."""
    async with ClientSession() as websession:
        schluter = SchluterApi(websession)

        with pytest.raises(ValueError, match="day must be"):
            await schluter.async_get_energy_usage(
                "test-session", "123456", datetime(2025, 2, 15)
            )


@pytest.mark.asyncio
async def test_set_temperature_uses_permanent_manual_mode():
    """Test setting a target uses the confirmed permanent Manual mode."""
    sessionid = "test-session"
    serialnumber = "123456"
    request_url = (
        f"{API_SET_THERMOSTAT_URL}?sessionId={sessionid}"
        f"&serialnumber={serialnumber}"
    )

    async with ClientSession() as websession:
        schluter = SchluterApi(websession)
        with aioresponses() as session_mock:

            def callback(_url, **kwargs):
                assert kwargs["json"] == {
                    "ManualTemperature": 2250,
                    "RegulationMode": REGULATION_MODE_MANUAL,
                    "VacationEnabled": False,
                }
                return CallbackResult(payload={"Success": True})

            session_mock.post(request_url, callback=callback)

            assert await schluter.async_set_temperature(sessionid, serialnumber, 22.5)


@pytest.mark.asyncio
async def test_set_regulation_mode_uses_temporary_manual_mode():
    """Test regulation-mode changes send the requested mode."""
    sessionid = "test-session"
    serialnumber = "123456"
    request_url = (
        f"{API_SET_THERMOSTAT_URL}?sessionId={sessionid}"
        f"&serialnumber={serialnumber}"
    )

    async with ClientSession() as websession:
        schluter = SchluterApi(websession)
        with aioresponses() as session_mock:

            def callback(_url, **kwargs):
                assert kwargs["json"] == {
                    "SerialNumber": serialnumber,
                    "RegulationMode": REGULATION_MODE_TEMPORARY_MANUAL,
                }
                return CallbackResult(payload={"Success": True})

            session_mock.post(request_url, callback=callback)

            assert await schluter.async_set_regulation_mode(
                sessionid, serialnumber, REGULATION_MODE_TEMPORARY_MANUAL
            )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method_name",
    [
        "async_get_current_thermostats",
        "async_set_temperature",
        "async_set_regulation_mode",
    ],
)
async def test_methods_reject_missing_session_id(method_name):
    """Test API methods reject a missing session ID consistently."""
    async with ClientSession() as websession:
        schluter = SchluterApi(websession)
        method = getattr(schluter, method_name)

        with pytest.raises(InvalidSessionIdError):
            if method_name == "async_get_current_thermostats":
                await method(None)
            elif method_name == "async_set_temperature":
                await method(None, "123456", 22.5)
            else:
                await method(None, "123456", REGULATION_MODE_MANUAL)


@pytest.mark.asyncio
async def test_set_regulation_mode_rejects_unsupported_mode():
    """Test unknown regulation modes are rejected before sending a request."""
    async with ClientSession() as websession:
        schluter = SchluterApi(websession)

        with pytest.raises(ValueError, match="Unsupported regulation mode"):
            await schluter.async_set_regulation_mode("test-session", "123456", 99)


@pytest.mark.asyncio
@pytest.mark.parametrize("temperature", [22.2, float("inf"), float("nan"), True])
async def test_set_temperature_rejects_invalid_values(temperature):
    """Test temperatures outside the API's finite half-degree values fail."""
    async with ClientSession() as websession:
        schluter = SchluterApi(websession)

        with pytest.raises(ValueError):
            await schluter.async_set_temperature("test-session", "123456", temperature)
