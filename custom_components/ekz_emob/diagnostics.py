"""Diagnostics support for EKZ E-Mobilität with token redaction."""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import EkzEmobConfigEntry
from .const import CONF_API_TOKEN

TO_REDACT: set[str] = {CONF_API_TOKEN}


async def async_get_config_entry_diagnostics(
    _hass: HomeAssistant,
    entry: EkzEmobConfigEntry,
) -> dict[str, Any]:
    """Return redacted diagnostic state for a config entry."""
    station_data = {
        box_id: asdict(box)
        for box_id, box in entry.runtime_data.station_coordinator.data.items()
    }
    history = entry.runtime_data.history_coordinator.data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "stations": station_data,
        "history_summary": {
            "total_sessions": history.total_sessions,
            "total_kwh": str(history.total_kwh),
            "total_cost_chf": str(history.total_cost_chf),
            "media_count": len(history.per_medium),
        },
    }
