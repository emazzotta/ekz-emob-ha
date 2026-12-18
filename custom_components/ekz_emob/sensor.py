"""Sensors for EKZ E-Mobilität charge boxes and private charging history."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData, RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EkzEmobConfigEntry
from .binary_sensor import build_device_info
from .coordinator import EkzHistoryCoordinator, EkzStationCoordinator
from .models import (
    AccessMediumTotals,
    ChargeBox,
    HistorySummary,
    LiveChargeSession,
    SessionCost,
    accumulate_session_cost,
)

CHF_CURRENCY = "CHF"
CHF_PER_KWH = "CHF/kWh"


def _as_float(value: Decimal | None, digits: int = 4) -> float | None:
    return round(float(value), digits) if value is not None else None


@dataclass(frozen=True, kw_only=True)
class EkzStationSensorDescription(SensorEntityDescription):
    """Description for a live station sensor."""

    value_fn: Callable[[ChargeBox], str | float | None]


@dataclass(frozen=True, kw_only=True)
class EkzHistorySensorDescription(SensorEntityDescription):
    """Description for an account-level private charging history sensor."""

    value_fn: Callable[[HistorySummary], str | int | float | datetime | None]
    attrs_fn: Callable[[HistorySummary], dict[str, Any]] | None = None


@dataclass(frozen=True, kw_only=True)
class EkzLiveSensorDescription(SensorEntityDescription):
    """Description for a live charging-session sensor."""

    value_fn: Callable[[LiveChargeSession | None], str | float | datetime | None]


def _live_power_watts(session: LiveChargeSession | None) -> float | None:
    if session is None or session.power_kw is None:
        return None
    return round(float(session.power_kw * 1000), 1)


def _live_session_energy(session: LiveChargeSession | None) -> float | None:
    if session is None or session.charged_kwh is None:
        return None
    return _as_float(session.charged_kwh, 3)


def _last_session_attrs(summary: HistorySummary) -> dict[str, Any]:
    session = summary.latest_session
    if session is None:
        return {}
    return {
        "session_id": session.session_id,
        "transaction_id": session.transaction_id,
        "charging_station": session.charging_station,
        "start_timestamp": (
            session.start_timestamp.isoformat() if session.start_timestamp else None
        ),
        "stop_timestamp": (
            session.stop_timestamp.isoformat() if session.stop_timestamp else None
        ),
        "high_tariff_kwh": _as_float(session.high_tariff_kwh, 3),
        "low_tariff_kwh": _as_float(session.low_tariff_kwh, 3),
        "id_tag": session.id_tag,
        "user": summary.latest_session_user,
    }


STATION_SENSORS: tuple[EkzStationSensorDescription, ...] = (
    EkzStationSensorDescription(
        key="connector_status",
        name="Connector Status",
        icon="mdi:ev-plug-type2",
        value_fn=lambda b: b.connector_status,
    ),
    EkzStationSensorDescription(
        key="charging_process_status",
        name="Charging Process Status",
        icon="mdi:ev-station",
        value_fn=lambda b: b.charging_process_status,
    ),
    EkzStationSensorDescription(
        key="connector_ocpp_status",
        name="Connector OCPP Status",
        icon="mdi:connection",
        value_fn=lambda b: b.connector_ocpp_status,
    ),
    EkzStationSensorDescription(
        key="tariff_current",
        name="Current Tariff",
        icon="mdi:clock-outline",
        value_fn=lambda b: b.tariff_current,
    ),
    EkzStationSensorDescription(
        key="current_price",
        name="Current Tariff Price",
        native_unit_of_measurement=CHF_PER_KWH,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
        icon="mdi:currency-usd",
        value_fn=lambda b: _as_float(b.current_price_chf_per_kwh, 4),
    ),
    EkzStationSensorDescription(
        key="tariff_high_price",
        name="High Tariff Price",
        native_unit_of_measurement=CHF_PER_KWH,
        suggested_display_precision=4,
        icon="mdi:currency-usd",
        value_fn=lambda b: _as_float(b.tariff_high_chf_per_kwh, 4),
    ),
    EkzStationSensorDescription(
        key="tariff_low_price",
        name="Low Tariff Price",
        native_unit_of_measurement=CHF_PER_KWH,
        suggested_display_precision=4,
        icon="mdi:currency-usd",
        value_fn=lambda b: _as_float(b.tariff_low_chf_per_kwh, 4),
    ),
)

HISTORY_SENSORS: tuple[EkzHistorySensorDescription, ...] = (
    EkzHistorySensorDescription(
        key="total_energy",
        name="Total Energy",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda h: _as_float(h.total_kwh, 3),
    ),
    EkzHistorySensorDescription(
        key="total_cost",
        name="Total Cost",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=CHF_CURRENCY,
        suggested_display_precision=2,
        value_fn=lambda h: _as_float(h.total_cost_chf, 2),
    ),
    EkzHistorySensorDescription(
        key="session_count",
        name="Charging Sessions",
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:counter",
        value_fn=lambda h: h.total_sessions,
    ),
    EkzHistorySensorDescription(
        key="last_session_energy",
        name="Last Session Energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda h: (
            _as_float(h.latest_session.total_kwh, 3) if h.latest_session else None
        ),
        attrs_fn=_last_session_attrs,
    ),
    EkzHistorySensorDescription(
        key="last_session_cost",
        name="Last Session Cost",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CHF_CURRENCY,
        suggested_display_precision=2,
        value_fn=lambda h: (
            _as_float(h.latest_session.cost_chf, 2) if h.latest_session else None
        ),
    ),
    EkzHistorySensorDescription(
        key="last_session_user",
        name="Last Session User",
        icon="mdi:account",
        value_fn=lambda h: h.latest_session_user,
    ),
    EkzHistorySensorDescription(
        key="last_session_end",
        name="Last Session End",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda h: (
            h.latest_session.stop_timestamp if h.latest_session else None
        ),
    ),
)

LIVE_SENSORS: tuple[EkzLiveSensorDescription, ...] = (
    EkzLiveSensorDescription(
        key="live_power",
        name="Live Power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=1,
        icon="mdi:flash",
        value_fn=_live_power_watts,
    ),
    EkzLiveSensorDescription(
        key="live_session_energy",
        name="Session Energy",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=3,
        icon="mdi:lightning-bolt",
        value_fn=_live_session_energy,
    ),
    EkzLiveSensorDescription(
        key="live_session_start",
        name="Session Start",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:clock-start",
        value_fn=lambda s: s.start_timestamp if s else None,
    ),
    EkzLiveSensorDescription(
        key="live_session_status",
        name="Session Status",
        icon="mdi:ev-station",
        value_fn=lambda s: s.status if s else None,
    ),
)


SESSION_COST = EkzLiveSensorDescription(
    key="live_session_cost",
    name="Session Cost",
    device_class=SensorDeviceClass.MONETARY,
    native_unit_of_measurement=CHF_CURRENCY,
    suggested_display_precision=2,
    icon="mdi:cash-clock",
    value_fn=lambda _: None,
)


SESSION_USER = EkzLiveSensorDescription(
    key="live_session_user",
    name="Session User",
    icon="mdi:account",
    value_fn=lambda _: None,
)


def _build_history_entities(
    history_coord: EkzHistoryCoordinator,
    primary_box: ChargeBox,
) -> list[SensorEntity]:
    device_info = build_device_info(primary_box)
    box_id = primary_box.charge_box_id
    entities: list[SensorEntity] = [
        EkzHistorySensor(history_coord, box_id, device_info, desc)
        for desc in HISTORY_SENSORS
    ]
    for id_tag, totals in history_coord.data.per_medium.items():
        label = totals.medium.display_name
        entities.append(
            EkzMediumEnergySensor(history_coord, box_id, device_info, id_tag, label)
        )
        entities.append(
            EkzMediumCostSensor(history_coord, box_id, device_info, id_tag, label)
        )
    return entities


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: EkzEmobConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up station, live-session, history, and per-RFID-chip sensors."""
    station_coord = entry.runtime_data.station_coordinator
    history_coord = entry.runtime_data.history_coordinator
    entities: list[SensorEntity] = [
        EkzStationSensor(station_coord, box_id, desc)
        for box_id in station_coord.data
        for desc in STATION_SENSORS
    ]
    entities.extend(
        EkzLiveSensor(station_coord, box_id, desc, history_coord)
        for box_id in station_coord.data
        for desc in LIVE_SENSORS
    )
    entities.extend(
        EkzSessionCostSensor(station_coord, box_id, SESSION_COST, history_coord)
        for box_id in station_coord.data
    )
    entities.extend(
        EkzSessionUserSensor(station_coord, box_id, SESSION_USER, history_coord)
        for box_id in station_coord.data
    )
    primary_box = next(iter(station_coord.data.values()), None)
    if primary_box is not None:
        entities.extend(_build_history_entities(history_coord, primary_box))

    async_add_entities(entities)


class EkzStationSensor(CoordinatorEntity[EkzStationCoordinator], SensorEntity):
    """Sensor backed by the fast station coordinator."""

    entity_description: EkzStationSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: EkzStationCoordinator,
        box_id: str,
        description: EkzStationSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self._box_id = box_id
        self.entity_description = description
        self._attr_unique_id = f"{box_id}_{description.key}"

    @property
    def _box(self) -> ChargeBox | None:
        return self.coordinator.data.get(self._box_id)

    @property
    def device_info(self) -> DeviceInfo | None:
        box = self._box
        return build_device_info(box) if box else None

    @property
    def native_value(self) -> str | float | None:
        box = self._box
        return self.entity_description.value_fn(box) if box else None


class EkzLiveSensor(CoordinatorEntity[EkzStationCoordinator], SensorEntity):
    """Sensor for the live telemetry of an ongoing charging session."""

    entity_description: EkzLiveSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: EkzStationCoordinator,
        box_id: str,
        description: EkzLiveSensorDescription,
        history_coordinator: EkzHistoryCoordinator,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._box_id = box_id
        self._history_coordinator = history_coordinator
        self._attr_unique_id = f"{box_id}_{description.key}"

    @property
    def _box(self) -> ChargeBox | None:
        return self.coordinator.data.get(self._box_id)

    @property
    def _session(self) -> LiveChargeSession | None:
        return self.coordinator.live_sessions.get(self._box_id)

    @property
    def device_info(self) -> DeviceInfo | None:
        box = self._box
        return build_device_info(box) if box else None

    @property
    def native_value(self) -> str | float | datetime | None:
        return self.entity_description.value_fn(self._session)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        session = self._session
        if session is None:
            return None
        return {
            "session_id": session.session_id,
            "transaction_id": session.transaction_id,
            "id_tag": session.id_tag,
            "user": self._resolve_user(session.id_tag),
            "tariff_status": session.tariff_status,
            "tariff_price": _as_float(session.tariff_price_chf_per_kwh, 4),
        }

    def _resolve_user(self, id_tag: str | None) -> str | None:
        history = self._history_coordinator.data
        if id_tag is None or history is None:
            return None
        totals = history.per_medium.get(id_tag)
        return totals.medium.display_name if totals else None


class EkzHistorySensor(CoordinatorEntity[EkzHistoryCoordinator], SensorEntity):
    """Account-wide private charging history sensor."""

    entity_description: EkzHistorySensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: EkzHistoryCoordinator,
        box_id: str,
        device_info: DeviceInfo,
        description: EkzHistorySensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{box_id}_{description.key}"
        self._attr_device_info = device_info

    @property
    def native_value(self) -> str | int | float | datetime | None:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)


class _EkzMediumBaseSensor(CoordinatorEntity[EkzHistoryCoordinator], SensorEntity):
    """Shared base for per-RFID-medium cumulative sensors."""

    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(
        self,
        coordinator: EkzHistoryCoordinator,
        box_id: str,
        device_info: DeviceInfo,
        id_tag: str,
        label: str,
        suffix: str,
    ) -> None:
        super().__init__(coordinator)
        self._id_tag = id_tag
        self._attr_device_info = device_info
        self._attr_unique_id = f"{box_id}_{id_tag.lower()}_{suffix}"
        self._label = label

    @property
    def _totals(self) -> AccessMediumTotals | None:
        return self.coordinator.data.per_medium.get(self._id_tag)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        totals = self._totals
        if totals is None:
            return {"id_tag": self._id_tag}
        return {
            "id_tag": totals.medium.id_tag,
            "serial_id": totals.medium.serial_id,
            "session_count": totals.session_count,
        }


class EkzMediumEnergySensor(_EkzMediumBaseSensor):
    """Total energy charged by a specific RFID chip."""

    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 2

    def __init__(
        self,
        coordinator: EkzHistoryCoordinator,
        box_id: str,
        device_info: DeviceInfo,
        id_tag: str,
        label: str,
    ) -> None:
        super().__init__(coordinator, box_id, device_info, id_tag, label, "total_kwh")
        self._attr_name = f"{label} Total Energy"

    @property
    def native_value(self) -> float | None:
        totals = self._totals
        return _as_float(totals.total_kwh, 3) if totals else None


class EkzMediumCostSensor(_EkzMediumBaseSensor):
    """Total cost charged by a specific RFID chip."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_native_unit_of_measurement = CHF_CURRENCY
    _attr_suggested_display_precision = 2

    def __init__(
        self,
        coordinator: EkzHistoryCoordinator,
        box_id: str,
        device_info: DeviceInfo,
        id_tag: str,
        label: str,
    ) -> None:
        super().__init__(coordinator, box_id, device_info, id_tag, label, "total_cost")
        self._attr_name = f"{label} Total Cost"

    @property
    def native_value(self) -> float | None:
        totals = self._totals
        return _as_float(totals.total_cost_chf, 2) if totals else None


class EkzSessionUserSensor(EkzLiveSensor):
    """RFID label of the running session's chip. Unknown while no session runs."""

    @property
    def native_value(self) -> str | None:
        session = self._session
        return self._resolve_user(session.id_tag) if session else None


class _SessionCostStoredData(ExtraStoredData):
    """Running session cost kept across Home Assistant restarts."""

    def __init__(self, cost: SessionCost | None) -> None:
        self.cost = cost

    def as_dict(self) -> dict[str, Any]:
        return self.cost.as_dict() if self.cost else {}


class EkzSessionCostSensor(EkzLiveSensor, RestoreEntity):
    """Estimated cost of the running session, each poll priced at its tariff.

    EKZ prices a session only after it ends; Last Session Cost then holds the
    exact figure. Unknown while no session runs.
    """

    def __init__(
        self,
        coordinator: EkzStationCoordinator,
        box_id: str,
        description: EkzLiveSensorDescription,
        history_coordinator: EkzHistoryCoordinator,
    ) -> None:
        super().__init__(coordinator, box_id, description, history_coordinator)
        self._cost: SessionCost | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        stored = await self.async_get_last_extra_data()
        if stored is not None:
            self._cost = SessionCost.from_dict(stored.as_dict())
        self._accumulate()

    def _handle_coordinator_update(self) -> None:
        self._accumulate()
        super()._handle_coordinator_update()

    def _accumulate(self) -> None:
        session = self._session
        if session is not None:
            self._cost = accumulate_session_cost(self._cost, session)

    @property
    def native_value(self) -> float | None:
        session = self._session
        cost = self._cost
        if session is None or cost is None or cost.session_id != session.session_id:
            return None
        return _as_float(cost.cost_chf, 2)

    @property
    def extra_restore_state_data(self) -> _SessionCostStoredData:
        return _SessionCostStoredData(self._cost)
