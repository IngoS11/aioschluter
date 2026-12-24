"""Async Python wrapper to get data from schluter ditra heat thermostats."""

import logging
import math
from datetime import date, datetime, timezone
from typing import Any, Optional

from aiohttp import ClientSession

from .const import (
    API_APPLICATION_ID,
    API_AUTH_URL,
    API_GET_ENERGY_USAGE_URL,
    API_GET_THERMOSTATS_URL,
    API_SET_THERMOSTAT_URL,
    HTTP_OK,
    HTTP_UNAUTHORIZED,
    MAX_ENERGY_HISTORY_DAYS,
    REGULATION_MODE_MANUAL,
    REGULATION_MODES,
)
from .thermostat import Thermostat

_LOGGER = logging.getLogger(__name__)


class SchluterApi:
    """Main class to perform Schluter API requests."""

    # Disable the Alternative Union Syntax, in 3.10
    # pylint: disable=consider-alternative-union-syntax

    def __init__(
        self,
        session: ClientSession,
    ):
        """Initialize."""
        self._username: Optional[str] = None
        self._password: Optional[str] = None
        self._session = session
        self._sessionid: Optional[str] = None
        self._sessionid_timestamp: Optional[datetime] = None

    @property
    def username(self):
        """Username."""
        return self._username

    @property
    def password(self):
        """Password."""
        return self._password

    @property
    def sessionid(self):
        """SessionId."""
        return self._sessionid

    @property
    def sessionid_timestamp(self):
        """Timestamp the session was created on."""
        return self._sessionid_timestamp

    @staticmethod
    def _extract_thermostats_from_data(
        data: dict[str, Any],
    ) -> dict[str, Thermostat]:
        thermostats: dict[str, Thermostat] = {}
        for group in data["Groups"]:
            for tdata in group["Thermostats"]:
                thermostats[tdata["SerialNumber"]] = Thermostat(tdata)
        return thermostats

    async def async_get_sessionid(self, username: str, password: str) -> str:
        """Validate the username and password for the Schluter API."""
        async with self._session.post(
            API_AUTH_URL,
            json={
                "Email": username,
                "Password": password,
                "Application": API_APPLICATION_ID,
            },
        ) as resp:
            if resp.status == HTTP_UNAUTHORIZED:
                raise InvalidUserPasswordError("Invalid username or password")
            if resp.status != HTTP_OK:
                raise ApiError(f"Invalid Response from Schluter API: {resp.status}")

            _LOGGER.debug(
                "Data retrieved from %s, status: %s", API_AUTH_URL, resp.status
            )
            data = await resp.json()

        if data["SessionId"] == "":
            if data.get("ErrorCode") in (1, 2):
                raise InvalidUserPasswordError("Invalid username or password")
            _LOGGER.error(
                "Unknown error code was returned by Schluter API: %s",
                data.get("ErrorCode"),
            )
            raise ApiError("Unknown ErrorCode was returned by Schluter Api")

        if not isinstance(data["SessionId"], str):
            raise ApiError("Invalid session ID was returned by Schluter API")

        self._username = username
        self._password = password
        self._sessionid = data["SessionId"]
        self._sessionid_timestamp = datetime.now(timezone.utc)
        return self._sessionid

    async def async_get_current_thermostats(
        self, sessionid: Optional[str]
    ) -> dict[str, Thermostat]:
        """Get the current settings for all thermostats."""
        sessionid = self._validate_sessionid(sessionid)

        self._sessionid = sessionid
        params = {"sessionId": sessionid}
        async with self._session.get(API_GET_THERMOSTATS_URL, params=params) as resp:
            if resp.status == HTTP_UNAUTHORIZED:
                raise InvalidSessionIdError(
                    "An invalid or expired sessionid was supplied"
                )
            if resp.status != HTTP_OK:
                raise ApiError(f"Invalid Response: {resp.status}")

            _LOGGER.debug(
                "Data retrieved from %s, status: %s",
                API_GET_THERMOSTATS_URL,
                resp.status,
            )
            data = await resp.json()
        return self._extract_thermostats_from_data(data)

    async def async_get_energy_usage(
        self,
        sessionid: Optional[str],
        serialnumber: str,
        day: date,
        history_days: int = 0,
    ) -> list[dict[str, Any]]:
        """Get energy usage for a caller-selected thermostat date.

        ``history_days`` adds that many preceding days to the response, up to
        29 days. The API records are returned as supplied so their date and
        hourly fields remain available to callers.
        """
        sessionid = self._validate_sessionid(sessionid)
        if isinstance(day, datetime) or not isinstance(day, date):
            raise ValueError("day must be a datetime.date")
        if (
            isinstance(history_days, bool)
            or not isinstance(history_days, int)
            or not 0 <= history_days <= MAX_ENERGY_HISTORY_DAYS
        ):
            raise ValueError(
                "history_days must be between 0 and "
                f"{MAX_ENERGY_HISTORY_DAYS}"
            )

        self._sessionid = sessionid
        params = {
            "sessionId": sessionid,
            "serialnumber": serialnumber,
            "view": "day",
            "date": day.strftime("%d/%m/%Y"),
            "history": str(history_days),
            "calc": "false",
            "weekstart": "monday",
        }
        async with self._session.get(
            API_GET_ENERGY_USAGE_URL,
            params=params,
        ) as resp:
            if resp.status == HTTP_UNAUTHORIZED:
                raise InvalidSessionIdError(
                    "An invalid or expired sessionid was supplied"
                )
            if resp.status != HTTP_OK:
                raise ApiError(f"Invalid Response: {resp.status}")

            _LOGGER.debug(
                "Energy usage retrieved from %s, status: %s",
                API_GET_ENERGY_USAGE_URL,
                resp.status,
            )
            data = await resp.json()

        if not isinstance(data, dict) or not isinstance(data.get("EnergyUsage"), list):
            raise ApiError("Invalid energy usage response from Schluter API")

        energy_usage = data["EnergyUsage"]
        if not all(isinstance(record, dict) for record in energy_usage):
            raise ApiError("Invalid energy usage records from Schluter API")
        return energy_usage

    async def async_set_temperature(
        self, sessionid: Optional[str], serialnumber: str, temperature: float
    ) -> bool:
        """Set the temperature and switch the thermostat to permanent Manual."""
        sessionid = self._validate_sessionid(sessionid)
        if (
            isinstance(temperature, bool)
            or not isinstance(temperature, (int, float))
            or not math.isfinite(temperature)
        ):
            raise ValueError("Temperature must be a finite number")
        if not math.isclose(temperature * 2, round(temperature * 2)):
            raise ValueError("Temperature must use half-degree increments")

        self._sessionid = sessionid
        adjusted_temp = round(temperature * 100)
        params = {"sessionId": sessionid, "serialnumber": serialnumber}

        async with self._session.post(
            API_SET_THERMOSTAT_URL,
            params=params,
            json={
                "ManualTemperature": adjusted_temp,
                "RegulationMode": REGULATION_MODE_MANUAL,
                "VacationEnabled": False,
            },
        ) as resp:
            if resp.status == HTTP_UNAUTHORIZED:
                raise InvalidSessionIdError(
                    "An invalid or expired sessionid was supplied"
                )
            if resp.status != HTTP_OK:
                raise ApiError(f"Invalid Response from Schluter API: {resp.status}")

            _LOGGER.debug(
                "Temperature set via %s, status: %s",
                API_SET_THERMOSTAT_URL,
                resp.status,
            )
            data = await resp.json()
        return data["Success"]

    async def async_set_regulation_mode(
        self, sessionid: Optional[str], serialnumber: str, mode: int
    ) -> bool:
        """Set the thermostat to Schedule, temporary Manual, or permanent Manual."""
        sessionid = self._validate_sessionid(sessionid)
        if (
            isinstance(mode, bool)
            or not isinstance(mode, int)
            or mode not in REGULATION_MODES
        ):
            raise ValueError(f"Unsupported regulation mode: {mode}")

        self._sessionid = sessionid
        params = {"sessionId": sessionid, "serialnumber": serialnumber}

        async with self._session.post(
            API_SET_THERMOSTAT_URL,
            params=params,
            json={"SerialNumber": serialnumber, "RegulationMode": mode},
        ) as resp:
            if resp.status == HTTP_UNAUTHORIZED:
                raise InvalidSessionIdError(
                    "An invalid or expired sessionid was supplied"
                )
            if resp.status != HTTP_OK:
                raise ApiError(f"Invalid Response from Schluter API: {resp.status}")

            _LOGGER.debug(
                "HVAC mode set via %s, status: %s",
                API_SET_THERMOSTAT_URL,
                resp.status,
            )
            data = await resp.json()
        return data["Success"]

    @staticmethod
    def _validate_sessionid(sessionid: Optional[str]) -> str:
        """Return a non-empty session ID or raise the library error."""
        if not isinstance(sessionid, str) or not sessionid.strip():
            raise InvalidSessionIdError("A non-empty session ID is required")
        return sessionid


class ApiError(Exception):
    """Raised when Schluter API request ended in error."""

    def __init__(self, status) -> None:
        """Initialize."""
        super().__init__(status)
        self.status = status


class InvalidUserPasswordError(Exception):
    """Raise when Username is incorrect."""

    def __init__(self, status: str) -> None:
        """Initialize."""
        super().__init__(status)
        self.status = status


class InvalidSessionIdError(Exception):
    """Raise when the Schluter Session Id is missing."""

    def __init__(self, status: str) -> None:
        """Initialize."""
        super().__init__(status)
        self.status = status
