"""Shared sanitized API response fixtures matching be.emob.ekz.ch."""

import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

_ROOT = Path(__file__).resolve().parent.parent


def _register_lightweight_package() -> None:
    """Expose custom_components.ekz_emob submodules without importing Home Assistant."""
    if "custom_components" not in sys.modules:
        cc = ModuleType("custom_components")
        cc.__path__ = [str(_ROOT / "custom_components")]
        sys.modules["custom_components"] = cc
    if "custom_components.ekz_emob" not in sys.modules:
        pkg = ModuleType("custom_components.ekz_emob")
        pkg.__path__ = [str(_ROOT / "custom_components" / "ekz_emob")]
        sys.modules["custom_components.ekz_emob"] = pkg


_register_lightweight_package()


@pytest.fixture
def stations_payload() -> dict[str, Any]:
    return {
        "message": "ok",
        "status_code": 200,
        "data": {
            "quantity": 1,
            "user_contract_exists": True,
            "charging_stations": [
                {
                    "invoiced": False,
                    "chargeBoxes": [
                        {
                            "chargeBoxId": "BOX_001",
                            "chargeBoxName": "Sample Garage PP1",
                            "online": True,
                            "connectorStatus": "occupied",
                            "chargingProcessStatus": "finished",
                            "plugType": "TYPE_2_OUTLET",
                            "connectors": [
                                {
                                    "connectorName": "Typ 2 Steckdose",
                                    "connectorId": 1,
                                    "status": "Finishing",
                                    "plugType": "TYPE_2_OUTLET",
                                    "tariff_data": {
                                        "prices": {
                                            "high": 32.2,
                                            "low": 28.37,
                                            "current": "low",
                                        }
                                    },
                                    "connectorStatus": "occupied",
                                    "chargingProcessStatus": "finished",
                                    "hasPermission": True,
                                }
                            ],
                        }
                    ],
                }
            ],
        },
    }


@pytest.fixture
def access_media_payload() -> dict[str, Any]:
    return {
        "message": "ok",
        "status_code": 200,
        "data": {
            "access_media": [
                {
                    "id": 10,
                    "idTag": "TAG_ALICE",
                    "serialId": "EKZ 000 101",
                    "label": "Alice",
                    "isLocked": False,
                    "registrationType": "rfid",
                },
                {
                    "id": 11,
                    "idTag": "TAG_BOB",
                    "serialId": "EKZ 000 102",
                    "label": "Bob",
                    "isLocked": False,
                    "registrationType": "rfid",
                },
            ]
        },
    }


@pytest.fixture
def live_session_payload() -> dict[str, Any]:
    """Flat /charging-stations/charging-live-data response, session ongoing."""
    return {
        "transaction_id": 9001,
        "starttimestamp": 1797091700,
        "stoptimestamp": None,
        "status": "ONGOING",
        "power": 0.2958,
        "charged_energy": 0.156,
        "id": 7001,
        "idTag": "TAG_ALICE",
        "chargeBoxId": "BOX_001",
        "connectorId": "1",
        "duration": None,
        "totalusage": None,
        "hightariffusage": None,
        "lowtariffusage": None,
        "hightariff": None,
        "lowtariff": None,
        "hightariffcost": None,
        "lowtariffcost": None,
        "totalcost": None,
        "metervaluestart": 20185268,
        "metervaluestop": None,
        "stationName": None,
        "stationStreet": None,
        "hightariff_pv": None,
        "hightariffusage_pv": None,
        "lowtariffusage_pv": None,
        "lowtariff_pv": None,
        "hightariffcost_pv": None,
        "lowtariffcost_pv": None,
        "current_tariff": {"tariff_status": "low", "tariff_price": 28.37},
    }


@pytest.fixture
def private_history_payload() -> dict[str, Any]:
    return {
        "message": "ok",
        "status_code": 200,
        "data": {
            "charges": [
                {
                    "id": 100,
                    "transaction_id": 5001,
                    "charging_station": "BOX_001",
                    "connector_id": "1",
                    "start_timestamp": "2026-12-06T20:00:00",
                    "stop_timestamp": "2026-12-06T23:00:00",
                    "total_delivered_kilowatts": 10.5,
                    "delivered_kilowatts_high_tariff": 0.5,
                    "delivered_kilowatts_low_tariff": 10.0,
                    "final_charging_cost": 3.00,
                    "id_tag": "TAG_BOB",
                    "status": 3,
                },
                {
                    "id": 101,
                    "transaction_id": 5002,
                    "charging_station": "BOX_001",
                    "connector_id": "1",
                    "start_timestamp": "2026-12-07T21:10:09",
                    "stop_timestamp": "2026-12-08T18:45:01",
                    "total_delivered_kilowatts": 12.81,
                    "delivered_kilowatts_high_tariff": 0,
                    "delivered_kilowatts_low_tariff": 12.81,
                    "final_charging_cost": 3.6342,
                    "id_tag": "TAG_ALICE",
                    "status": 3,
                },
                {
                    "id": 102,
                    "transaction_id": 5003,
                    "charging_station": "BOX_001",
                    "connector_id": "1",
                    "start_timestamp": "2026-12-05T19:00:00",
                    "stop_timestamp": "2026-12-05T20:30:00",
                    "total_delivered_kilowatts": 0.76,
                    "delivered_kilowatts_high_tariff": 0,
                    "delivered_kilowatts_low_tariff": 0.76,
                    "final_charging_cost": 0.22,
                    "id_tag": "TAG_ALICE",
                    "status": 3,
                },
            ]
        },
    }
