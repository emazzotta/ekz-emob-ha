"""Constants for the EKZ E-Mobilität integration."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "ekz_emob"
BASE_URL: Final = "https://be.emob.ekz.ch"
DEVICE_HEADER: Final = "WEB"
DEFAULT_LANGUAGE: Final = "EN"
LOCAL_TIMEZONE: Final = "Europe/Zurich"

CONF_API_TOKEN: Final = "api_token"

SERVICE_GET_SESSIONS: Final = "get_sessions"
ATTR_START_TIME: Final = "start_time"

STATION_SCAN_INTERVAL: Final = timedelta(seconds=60)
HISTORY_SCAN_INTERVAL: Final = timedelta(minutes=30)
REQUEST_TIMEOUT_SECONDS: Final = 20

ENDPOINT_USER_CHARGING_STATIONS: Final = "/charging-stations/user-charging-stations"
ENDPOINT_PRIVATE_HISTORY: Final = "/charges/private-history"
ENDPOINT_ACCESS_MEDIUMS: Final = "/access-mediums/user"
ENDPOINT_CHARGING_LIVE_DATA: Final = "/charging-stations/charging-live-data"

# The live-data endpoint answers these when no session runs on the connector.
NO_LIVE_SESSION_STATUSES: Final = frozenset({400, 404})
