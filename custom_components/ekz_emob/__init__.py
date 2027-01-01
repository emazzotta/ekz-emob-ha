"""EKZ E-Mobilität integration setup."""

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import EkzEmobApiClient
from .const import CONF_API_TOKEN, DOMAIN
from .coordinator import EkzHistoryCoordinator, EkzStationCoordinator
from .services import async_register_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS: tuple[Platform, ...] = (Platform.BINARY_SENSOR, Platform.SENSOR)


@dataclass
class EkzEmobRuntimeData:
    """Runtime objects attached to a config entry."""

    client: EkzEmobApiClient
    station_coordinator: EkzStationCoordinator
    history_coordinator: EkzHistoryCoordinator


type EkzEmobConfigEntry = ConfigEntry[EkzEmobRuntimeData]


async def async_setup(hass: HomeAssistant, _config: ConfigType) -> bool:
    """Register the actions, which stay while a station is reloaded."""
    async_register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: EkzEmobConfigEntry) -> bool:
    """Set up EKZ E-Mobilität from a config entry."""
    session = async_get_clientsession(hass)
    client = EkzEmobApiClient(session=session, token=entry.data[CONF_API_TOKEN])

    history_coordinator = EkzHistoryCoordinator(hass, client)
    station_coordinator = EkzStationCoordinator(
        hass,
        client,
        on_session_finished=lambda: hass.async_create_task(
            history_coordinator.async_request_refresh()
        ),
    )

    await station_coordinator.async_config_entry_first_refresh()
    await history_coordinator.async_config_entry_first_refresh()

    entry.runtime_data = EkzEmobRuntimeData(
        client=client,
        station_coordinator=station_coordinator,
        history_coordinator=history_coordinator,
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EkzEmobConfigEntry) -> bool:
    """Unload a config entry."""
    return bool(await hass.config_entries.async_unload_platforms(entry, PLATFORMS))
