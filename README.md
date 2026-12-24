# Schluter API Python wrapper

An async Python wrapper for the [Schluter DITRA-HEAT-E-WiFi](https://www.schluter.com/schluter-us/en_US/ditra-heat-wifi) thermostat.

## User

Create a user for your thermostats at [https://ditra-heat-e-wifi.schluter.com/](https://ditra-heat-e-wifi.schluter.com/)

## Install

Python 3.12 or newer is required. Install the most recent version of the
library from [Python Package Index](https://pypi.org/project/aioschluter/):

```
pip install aioschluter
```

## Basic example

```python
import asyncio

from aiohttp import ClientError, ClientSession

from aioschluter import (
    ApiError,
    InvalidUserPasswordError,
    InvalidSessionIdError,
    SchluterApi,
)

# Use the username and password for the Schluter thermostat website.
SCHLUTER_USERNAME = "XXXX"
SCHLUTER_PASSWORD = "XXXX"

async def main() -> None:
    async with ClientSession() as websession:
        try:
            schluter = SchluterApi(websession)

            sessionid = await schluter.async_get_sessionid(
                SCHLUTER_USERNAME, SCHLUTER_PASSWORD
            )
            thermostats = await schluter.async_get_current_thermostats(sessionid)
        except (
            ApiError,
            ClientError,
            InvalidUserPasswordError,
            InvalidSessionIdError,
        ) as error:
            print(f"Error: {error}")
        else:
            for thermostat in thermostats.values():
                print(thermostat)


asyncio.run(main())
```

`async_set_temperature` sets the target and switches the thermostat to
permanent Manual mode. Temperatures must use half-degree increments.
Regulation mode constants are available from `aioschluter.const`:

- `REGULATION_MODE_SCHEDULE` (`1`)
- `REGULATION_MODE_TEMPORARY_MANUAL` (`2`)
- `REGULATION_MODE_MANUAL` (`3`, permanent Manual)
