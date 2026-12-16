"""Unit tests for the async EKZ E-Mobilität API client."""

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest

from custom_components.ekz_emob.api import (
    EkzEmobApiClient,
    EkzEmobAuthError,
    EkzEmobConnectionError,
    normalize_token,
)


def _mock_session(
    status: int, json_data: Any = None, exc: Exception | None = None
) -> MagicMock:
    response = AsyncMock()
    response.status = status
    response.json = AsyncMock(return_value=json_data)

    cm = MagicMock()
    if exc is not None:
        cm.__aenter__ = AsyncMock(side_effect=exc)
    else:
        cm.__aenter__ = AsyncMock(return_value=response)
    cm.__aexit__ = AsyncMock(return_value=None)

    session = MagicMock(spec=aiohttp.ClientSession)
    session.request = MagicMock(return_value=cm)
    return session


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("abcdef1234", "abcdef1234"),
        ("  abcdef1234  ", "abcdef1234"),
        ("Token abcdef1234", "abcdef1234"),
        ("token   abcdef1234 ", "abcdef1234"),
    ],
)
def test_should_normalize_token_prefix_and_whitespace(raw: str, expected: str) -> None:
    assert normalize_token(raw) == expected


async def test_should_fetch_charge_boxes_with_expected_headers_and_body(
    stations_payload: dict[str, Any],
) -> None:
    session = _mock_session(200, stations_payload)
    client = EkzEmobApiClient(session=session, token="Token testtoken")

    boxes = await client.get_charge_boxes()

    assert len(boxes) == 1
    assert boxes[0].charge_box_id == "BOX_001"
    call_args = session.request.call_args
    assert call_args.args[0] == "POST"
    assert call_args.args[1].endswith("/charging-stations/user-charging-stations")
    assert call_args.kwargs["headers"]["Authorization"] == "Token testtoken"
    assert call_args.kwargs["headers"]["device"] == "WEB"
    assert call_args.kwargs["json"] == {"language": "EN"}


async def test_should_fetch_access_media_and_private_history(
    access_media_payload: dict[str, Any],
    private_history_payload: dict[str, Any],
) -> None:
    media_client = EkzEmobApiClient(
        session=_mock_session(200, access_media_payload),
        token="testtoken",
    )
    history_client = EkzEmobApiClient(
        session=_mock_session(200, private_history_payload),
        token="testtoken",
    )

    media = await media_client.get_access_media()
    sessions = await history_client.get_private_history()

    assert len(media) == 2
    assert len(sessions) == 3


@pytest.mark.parametrize("status_code", [401, 403])
async def test_should_raise_auth_error_when_token_is_rejected(status_code: int) -> None:
    client = EkzEmobApiClient(session=_mock_session(status_code, {}), token="badtoken")

    with pytest.raises(EkzEmobAuthError):
        await client.get_charge_boxes()


async def test_should_raise_connection_error_on_upstream_500() -> None:
    client = EkzEmobApiClient(session=_mock_session(500, {}), token="testtoken")

    with pytest.raises(EkzEmobConnectionError):
        await client.get_private_history()


async def test_should_raise_connection_error_on_timeout() -> None:
    client = EkzEmobApiClient(
        session=_mock_session(200, exc=TimeoutError()),
        token="testtoken",
    )

    with pytest.raises(EkzEmobConnectionError, match="TimeoutError"):
        await client.get_access_media()


async def test_should_fetch_live_session_with_expected_headers_and_body(
    live_session_payload: dict[str, Any],
) -> None:
    session = _mock_session(200, live_session_payload)
    client = EkzEmobApiClient(session=session, token="testtoken")

    live = await client.get_charging_live_data("BOX_001", 1)

    assert live is not None
    assert live.transaction_id == 9001
    assert live.status == "ONGOING"
    call_args = session.request.call_args
    assert call_args.args[0] == "POST"
    assert call_args.args[1].endswith("/charging-stations/charging-live-data")
    assert call_args.kwargs["headers"]["Authorization"] == "Token testtoken"
    assert call_args.kwargs["headers"]["device"] == "WEB"
    assert call_args.kwargs["json"] == {"charge_box_id": "BOX_001", "connector_id": 1}


@pytest.mark.parametrize("status_code", [400, 404])
async def test_should_return_none_when_no_live_session_runs(
    status_code: int,
) -> None:
    client = EkzEmobApiClient(
        session=_mock_session(status_code, {"message": "Invalid request."}),
        token="testtoken",
    )

    live = await client.get_charging_live_data("BOX_001", 1)

    assert live is None


@pytest.mark.parametrize("status_code", [401, 403])
async def test_should_raise_auth_error_when_live_data_is_rejected(
    status_code: int,
) -> None:
    client = EkzEmobApiClient(
        session=_mock_session(status_code, {}),
        token="badtoken",
    )

    with pytest.raises(EkzEmobAuthError):
        await client.get_charging_live_data("BOX_001", 1)
