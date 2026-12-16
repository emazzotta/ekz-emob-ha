"""Async API client for the EKZ E-Mobilität backend."""

from typing import Any

import aiohttp

from .const import (
    BASE_URL,
    DEFAULT_LANGUAGE,
    DEVICE_HEADER,
    ENDPOINT_ACCESS_MEDIUMS,
    ENDPOINT_CHARGING_LIVE_DATA,
    ENDPOINT_PRIVATE_HISTORY,
    ENDPOINT_USER_CHARGING_STATIONS,
    NO_LIVE_SESSION_STATUSES,
    REQUEST_TIMEOUT_SECONDS,
)
from .models import (
    AccessMedium,
    ChargeBox,
    ChargeSession,
    LiveChargeSession,
    parse_access_media,
    parse_charge_boxes,
    parse_charge_sessions,
    parse_live_session,
)


class EkzEmobError(Exception):
    """Base error for EKZ E-Mobilität API failures."""


class EkzEmobAuthError(EkzEmobError):
    """Authentication token rejected or expired."""


class EkzEmobConnectionError(EkzEmobError):
    """Network or unexpected upstream HTTP error."""


def normalize_token(raw_token: str) -> str:
    """Strip whitespace and an optional leading 'Token ' prefix."""
    cleaned = raw_token.strip()
    if cleaned.lower().startswith("token "):
        return cleaned[6:].strip()
    return cleaned


class EkzEmobApiClient:
    """HTTP client for https://be.emob.ekz.ch."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token: str,
        base_url: str = BASE_URL,
    ) -> None:
        self._session = session
        self._token = normalize_token(token)
        self._base_url = base_url.rstrip("/")
        self._timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Token {self._token}",
            "device": DEVICE_HEADER,
            "Accept": "application/json",
        }

    async def _request_json(
        self,
        method: str,
        path: str,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        try:
            async with self._session.request(
                method,
                url,
                headers=self._headers(),
                json=json_body,
                timeout=self._timeout,
            ) as response:
                return await self._handle_response(response, path)
        except EkzEmobError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise EkzEmobConnectionError(f"Request to {path} failed: {err!r}") from err

    async def _handle_response(
        self,
        response: aiohttp.ClientResponse,
        path: str,
    ) -> dict[str, Any]:
        if response.status in (401, 403):
            raise EkzEmobAuthError(
                f"Authentication failed on {path} ({response.status})"
            )
        if response.status != 200:
            raise EkzEmobConnectionError(f"Unexpected HTTP {response.status} on {path}")
        try:
            payload: Any = await response.json(content_type=None)
        except ValueError as err:
            raise EkzEmobConnectionError(f"Invalid JSON from {path}") from err
        if not isinstance(payload, dict):
            raise EkzEmobConnectionError(f"Unexpected JSON root type from {path}")
        return payload

    async def get_charge_boxes(
        self,
        language: str = DEFAULT_LANGUAGE,
    ) -> tuple[ChargeBox, ...]:
        """Fetch the user's assigned charging stations and live tariff prices."""
        payload = await self._request_json(
            "POST",
            ENDPOINT_USER_CHARGING_STATIONS,
            json_body={"language": language},
        )
        return parse_charge_boxes(payload)

    async def get_access_media(self) -> tuple[AccessMedium, ...]:
        """Fetch RFID chips and labels registered to the user."""
        payload = await self._request_json("GET", ENDPOINT_ACCESS_MEDIUMS)
        return parse_access_media(payload)

    async def get_private_history(self) -> tuple[ChargeSession, ...]:
        """Fetch all private charging sessions."""
        payload = await self._request_json("GET", ENDPOINT_PRIVATE_HISTORY)
        return parse_charge_sessions(payload)

    async def get_charging_live_data(
        self,
        charge_box_id: str,
        connector_id: int | str,
    ) -> LiveChargeSession | None:
        """Fetch live telemetry for the session running on one connector.

        Returns ``None`` when the backend reports no live session for the
        connector (HTTP 400 or 404); other failures raise as usual.
        """
        try:
            async with self._session.request(
                "POST",
                f"{self._base_url}{ENDPOINT_CHARGING_LIVE_DATA}",
                headers=self._headers(),
                json={
                    "charge_box_id": charge_box_id,
                    "connector_id": connector_id,
                },
                timeout=self._timeout,
            ) as response:
                if response.status in NO_LIVE_SESSION_STATUSES:
                    return None
                payload = await self._handle_response(
                    response, ENDPOINT_CHARGING_LIVE_DATA
                )
        except EkzEmobError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise EkzEmobConnectionError(
                f"Request to {ENDPOINT_CHARGING_LIVE_DATA} failed: {err!r}"
            ) from err
        return parse_live_session(payload)
