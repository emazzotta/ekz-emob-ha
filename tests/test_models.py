"""Unit tests for EKZ E-Mobilität response parsing and aggregation."""

from datetime import datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from custom_components.ekz_emob.models import (
    carry_over_telemetry,
    parse_access_media,
    parse_charge_boxes,
    parse_charge_sessions,
    parse_live_session,
    summarize_history,
)


def test_should_parse_charge_box_and_convert_rappen_prices_to_chf(
    stations_payload: dict[str, Any],
) -> None:
    boxes = parse_charge_boxes(stations_payload)

    assert len(boxes) == 1
    box = boxes[0]
    assert box.charge_box_id == "BOX_001"
    assert box.name == "Sample Garage PP1"
    assert box.online is True
    assert box.connector_status == "occupied"
    assert box.charging_process_status == "finished"
    assert box.connector_ocpp_status == "Finishing"
    assert box.connector_id == "1"
    assert box.tariff_current == "low"
    assert box.tariff_high_chf_per_kwh == Decimal("0.322")
    assert box.tariff_low_chf_per_kwh == Decimal("0.2837")
    assert box.current_price_chf_per_kwh == Decimal("0.2837")


def test_should_select_high_tariff_price_when_high_tariff_is_active(
    stations_payload: dict[str, Any],
) -> None:
    connector = stations_payload["data"]["charging_stations"][0]["chargeBoxes"][0][
        "connectors"
    ][0]
    connector["tariff_data"]["prices"]["current"] = "high"

    box = parse_charge_boxes(stations_payload)[0]

    assert box.current_price_chf_per_kwh == Decimal("0.322")


def test_should_parse_live_session_with_unix_timestamp_and_rappen_tariff(
    live_session_payload: dict[str, Any],
) -> None:
    session = parse_live_session(live_session_payload)

    assert session.transaction_id == 9001
    assert session.session_id == 7001
    assert session.charge_box_id == "BOX_001"
    assert session.connector_id == "1"
    assert session.status == "ONGOING"
    assert session.start_timestamp == datetime(
        2026, 12, 12, 17, 8, 20, tzinfo=ZoneInfo("Europe/Zurich")
    )
    assert session.power_kw == Decimal("0.2958")
    assert session.charged_kwh == Decimal("0.156")
    assert session.id_tag == "TAG_ALICE"
    assert session.tariff_status == "low"
    assert session.tariff_price_chf_per_kwh == Decimal("0.2837")


def test_should_parse_live_session_with_missing_fields_as_none() -> None:
    session = parse_live_session({})

    assert session.transaction_id is None
    assert session.session_id is None
    assert session.charge_box_id == ""
    assert session.connector_id is None
    assert session.status == "unknown"
    assert session.start_timestamp is None
    assert session.power_kw is None
    assert session.charged_kwh is None
    assert session.id_tag is None
    assert session.tariff_status is None
    assert session.tariff_price_chf_per_kwh is None


def test_should_handle_missing_connectors_without_failing() -> None:
    payload: dict[str, Any] = {
        "data": {
            "charging_stations": [
                {
                    "chargeBoxes": [
                        {
                            "chargeBoxId": "BOX_EMPTY",
                            "chargeBoxName": "Empty Box",
                            "online": False,
                            "connectors": [],
                        }
                    ]
                }
            ]
        }
    }

    box = parse_charge_boxes(payload)[0]

    assert box.online is False
    assert box.connector_ocpp_status is None
    assert box.current_price_chf_per_kwh is None


def test_should_attach_zurich_timezone_to_naive_session_timestamps(
    private_history_payload: dict[str, Any],
) -> None:
    sessions = parse_charge_sessions(private_history_payload)

    assert sessions[1].start_timestamp is not None
    assert sessions[1].start_timestamp.tzinfo == ZoneInfo("Europe/Zurich")
    assert sessions[1].stop_timestamp is not None
    assert sessions[1].stop_timestamp.tzinfo == ZoneInfo("Europe/Zurich")


def test_should_summarize_totals_latest_session_and_per_rfid_chip(
    private_history_payload: dict[str, Any],
    access_media_payload: dict[str, Any],
) -> None:
    sessions = parse_charge_sessions(private_history_payload)
    media = parse_access_media(access_media_payload)

    summary = summarize_history(sessions, media)

    assert summary.total_sessions == 3
    assert summary.total_kwh == Decimal("24.07")
    assert summary.total_cost_chf == Decimal("6.8542")
    assert summary.latest_session is not None
    assert summary.latest_session.session_id == 101
    assert summary.latest_session_user == "Alice"

    alice = summary.per_medium["TAG_ALICE"]
    assert alice.session_count == 2
    assert alice.total_kwh == Decimal("13.57")
    assert alice.total_cost_chf == Decimal("3.8542")

    bob = summary.per_medium["TAG_BOB"]
    assert bob.session_count == 1
    assert bob.total_kwh == Decimal("10.5")
    assert bob.total_cost_chf == Decimal("3.00")


def test_should_handle_null_numeric_and_timestamp_fields_in_sessions() -> None:
    payload: dict[str, Any] = {
        "data": {
            "charges": [
                {
                    "id": 200,
                    "transaction_id": None,
                    "charging_station": "BOX_001",
                    "start_timestamp": None,
                    "stop_timestamp": None,
                    "total_delivered_kilowatts": None,
                    "delivered_kilowatts_high_tariff": None,
                    "delivered_kilowatts_low_tariff": None,
                    "final_charging_cost": None,
                    "id_tag": None,
                }
            ]
        }
    }

    sessions = parse_charge_sessions(payload)
    summary = summarize_history(sessions, ())

    assert summary.total_sessions == 1
    assert summary.total_kwh == Decimal("0")
    assert summary.total_cost_chf == Decimal("0")
    assert summary.latest_session is not None
    assert summary.latest_session.cost_chf is None
    assert summary.latest_session_user is None


def test_should_keep_last_power_and_energy_when_same_session_omits_them(
    live_session_payload: dict[str, Any],
) -> None:
    previous = parse_live_session(live_session_payload)
    gap = parse_live_session(
        live_session_payload | {"power": None, "charged_energy": None}
    )

    result = carry_over_telemetry(previous, gap)

    assert result.power_kw == previous.power_kw
    assert result.charged_kwh == previous.charged_kwh


def test_should_take_new_values_when_same_session_reports_them(
    live_session_payload: dict[str, Any],
) -> None:
    previous = parse_live_session(live_session_payload)
    current = parse_live_session(live_session_payload | {"charged_energy": 0.5})

    result = carry_over_telemetry(previous, current)

    assert result.charged_kwh == Decimal("0.5")


def test_should_not_carry_values_into_a_new_session(
    live_session_payload: dict[str, Any],
) -> None:
    previous = parse_live_session(live_session_payload)
    new_session = parse_live_session(
        live_session_payload | {"id": 7002, "power": None, "charged_energy": None}
    )

    result = carry_over_telemetry(previous, new_session)

    assert result.power_kw is None
    assert result.charged_kwh is None
