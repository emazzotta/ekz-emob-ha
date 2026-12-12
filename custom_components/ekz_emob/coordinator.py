"""DataUpdateCoordinators for the EKZ E-Mobilität integration."""

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import EkzEmobApiClient, EkzEmobAuthError, EkzEmobError
from .const import DOMAIN, HISTORY_SCAN_INTERVAL, STATION_SCAN_INTERVAL
from .models import ChargeBox, HistorySummary, summarize_history

_LOGGER = logging.getLogger(__name__)


class EkzHistoryCoordinator(DataUpdateCoordinator[HistorySummary]):
    """Slow coordinator for private charging history and RFID access media."""

    def __init__(self, hass: HomeAssistant, client: EkzEmobApiClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_history",
            update_interval=HISTORY_SCAN_INTERVAL,
        )
        self._client = client

    async def _async_update_data(self) -> HistorySummary:
        try:
            sessions, access_media = await asyncio.gather(
                self._client.get_private_history(),
                self._client.get_access_media(),
            )
        except EkzEmobAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except EkzEmobError as err:
            raise UpdateFailed(str(err)) from err
        return summarize_history(sessions, access_media)


class EkzStationCoordinator(DataUpdateCoordinator[dict[str, ChargeBox]]):
    """Fast coordinator for live charge-box status and HT/NT tariff prices."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: EkzEmobApiClient,
        on_session_finished: Callable[[], Any] | None = None,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_stations",
            update_interval=STATION_SCAN_INTERVAL,
        )
        self._client = client
        self._on_session_finished = on_session_finished
        self._last_process_status: dict[str, str] = {}

    async def _async_update_data(self) -> dict[str, ChargeBox]:
        try:
            boxes = await self._client.get_charge_boxes()
        except EkzEmobAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except EkzEmobError as err:
            raise UpdateFailed(str(err)) from err

        mapped = {box.charge_box_id: box for box in boxes}
        self._detect_finished_sessions(mapped)
        return mapped

    def _detect_finished_sessions(self, boxes: dict[str, ChargeBox]) -> None:
        finished_detected = False
        for box_id, box in boxes.items():
            previous = self._last_process_status.get(box_id)
            current = box.charging_process_status.lower()
            if (
                previous is not None
                and previous != "finished"
                and current == "finished"
            ):
                finished_detected = True
            self._last_process_status[box_id] = current

        if finished_detected and self._on_session_finished is not None:
            self._on_session_finished()
