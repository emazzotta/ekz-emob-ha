"""Actions of the EKZ E-Mobilität integration."""

from datetime import datetime
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import ATTR_START_TIME, DOMAIN, SERVICE_GET_SESSIONS
from .models import list_sessions

GET_SESSIONS_SCHEMA = vol.Schema({vol.Optional(ATTR_START_TIME): cv.datetime})


@callback
def async_register_services(hass: HomeAssistant) -> None:
    """Register the integration's actions."""

    @callback
    def get_sessions(call: ServiceCall) -> dict[str, Any]:
        entries = [
            entry
            for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED
        ]
        if not entries:
            raise ServiceValidationError("No EKZ charging station is loaded")
        start: datetime | None = call.data.get(ATTR_START_TIME)
        histories = (entry.runtime_data.history_coordinator.data for entry in entries)
        return {
            "sessions": list_sessions(
                histories, dt_util.as_local(start) if start else None
            )
        }

    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_SESSIONS,
        get_sessions,
        schema=GET_SESSIONS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
