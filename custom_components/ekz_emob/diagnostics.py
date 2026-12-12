"""Diagnostics support for EKZ E-Mobilität with token redaction."""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import EkzEmobConfigEntry
from .const import CONF_API_TOKEN

TO_REDACT: set[str] = {CONF_API_TOKEN, "id_tag"}


async def async_get_config_entry_diagnostics(
    _hass: HomeAssistant,
    entry: EkzEmobConfigEntry,
) -> dict[str, Any]:
    """Return redacted diagnostic state for a config entry."""
    station_coordinator = entry.runtime_data.station_coordinator
    station_data = {
        box_id: asdict(box) for box_id, box in station_coordinator.data.items()
    }
    live_sessions = {
        box_id: asdict(session)
        for box_id, session in station_coordinator.live_sessions.items()
    }
    history = entry.runtime_data.history_coordinator.data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "stations": station_data,
        "live_sessions": live_sessions,
        "history_summary": {
            "total_sessions": history.total_sessions,
            "total_kwh": str(history.total_kwh),
            "total_cost_chf": str(history.total_cost_chf),
            "media_count": len(history.per_medium),
        },
    }
