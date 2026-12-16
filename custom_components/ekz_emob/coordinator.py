"""DataUpdateCoordinators for the EKZ E-Mobilität integration."""

import asyncio
import logging
from collections.abc import Callable, Mapping
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import EkzEmobApiClient, EkzEmobAuthError, EkzEmobError
from .const import DOMAIN, HISTORY_SCAN_INTERVAL, STATION_SCAN_INTERVAL
from .models import (
    ChargeBox,
    HistorySummary,
    LiveChargeSession,
    carry_over_telemetry,
    summarize_history,
)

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
    """Fast coordinator for live charge-box status and HT/NT tariff prices.

    While a charging session is active on a box it also polls the
    charging-live-data endpoint and exposes the result via
    :attr:`live_sessions`.
    """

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
        self._live_sessions: dict[str, LiveChargeSession] = {}

    @property
    def live_sessions(self) -> Mapping[str, LiveChargeSession]:
        """Latest live telemetry per charge box, active sessions only."""
        return self._live_sessions

    async def _async_update_data(self) -> dict[str, ChargeBox]:
        try:
            boxes = await self._client.get_charge_boxes()
        except EkzEmobAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except EkzEmobError as err:
            raise UpdateFailed(str(err)) from err

        mapped = {box.charge_box_id: box for box in boxes}
        self._detect_finished_sessions(mapped)
        await self._async_update_live_sessions(mapped)
        return mapped

    def _active_connectors(self, boxes: Mapping[str, ChargeBox]) -> dict[str, str]:
        """Map charge box id to connector id for boxes with a running session."""
        active: dict[str, str] = {}
        for box_id, box in boxes.items():
            if box.charging_process_status.lower() == "active" and box.connector_id:
                active[box_id] = box.connector_id
        return active

    async def _async_update_live_sessions(self, boxes: dict[str, ChargeBox]) -> None:
        """Refresh live telemetry for active boxes; a failure never fails the update."""
        active = self._active_connectors(boxes)
        for box_id in set(self._live_sessions) - set(active):
            del self._live_sessions[box_id]
        if not active:
            return
        results = await asyncio.gather(
            *(
                self._client.get_charging_live_data(box_id, connector_id)
                for box_id, connector_id in active.items()
            ),
            return_exceptions=True,
        )
        for box_id, result in zip(active, results, strict=True):
            self._store_live_session(box_id, result)

    def _store_live_session(
        self,
        box_id: str,
        result: LiveChargeSession | BaseException | None,
    ) -> None:
        if isinstance(result, EkzEmobAuthError):
            raise ConfigEntryAuthFailed(str(result))
        if isinstance(result, BaseException):
            _LOGGER.warning("Live session fetch failed for %s: %s", box_id, result)
            return
        if result is None:
            self._live_sessions.pop(box_id, None)
            return
        self._live_sessions[box_id] = carry_over_telemetry(
            self._live_sessions.get(box_id), result
        )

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
