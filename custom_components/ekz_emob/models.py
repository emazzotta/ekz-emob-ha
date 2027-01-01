"""Data models and pure parsers for EKZ E-Mobilität API responses."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Final
from zoneinfo import ZoneInfo

from .const import LOCAL_TIMEZONE

RAPPEN_PER_CHF: Final = Decimal("100")
ZURICH_TZ: Final = ZoneInfo(LOCAL_TIMEZONE)


@dataclass(frozen=True)
class ChargeBox:
    """State snapshot of a single EKZ charge box."""

    charge_box_id: str
    name: str
    online: bool
    connector_status: str
    charging_process_status: str
    connector_ocpp_status: str | None
    connector_id: str | None
    plug_type: str
    tariff_current: str | None
    tariff_high_chf_per_kwh: Decimal | None
    tariff_low_chf_per_kwh: Decimal | None

    @property
    def current_price_chf_per_kwh(self) -> Decimal | None:
        """Return the active tariff price in CHF/kWh."""
        if self.tariff_current == "low":
            return self.tariff_low_chf_per_kwh
        if self.tariff_current == "high":
            return self.tariff_high_chf_per_kwh
        return None


@dataclass(frozen=True)
class AccessMedium:
    """RFID chip or access medium registered to the user."""

    medium_id: int
    id_tag: str
    serial_id: str
    label: str
    is_locked: bool
    registration_type: str

    @property
    def display_name(self) -> str:
        """Return the most human-readable name available."""
        return self.label or self.serial_id or self.id_tag


@dataclass(frozen=True)
class ChargeSession:
    """Single historical charging session."""

    session_id: int
    transaction_id: int | None
    charging_station: str
    start_timestamp: datetime | None
    stop_timestamp: datetime | None
    total_kwh: Decimal
    high_tariff_kwh: Decimal
    low_tariff_kwh: Decimal
    cost_chf: Decimal | None
    id_tag: str | None


@dataclass(frozen=True)
class LiveChargeSession:
    """Live telemetry of an ongoing charging session."""

    transaction_id: int | None
    session_id: int | None
    charge_box_id: str
    connector_id: str | None
    status: str
    start_timestamp: datetime | None
    power_kw: Decimal | None
    charged_kwh: Decimal | None
    id_tag: str | None
    tariff_status: str | None
    tariff_price_chf_per_kwh: Decimal | None


@dataclass(frozen=True)
class AccessMediumTotals:
    """Aggregated charging totals for one RFID access medium."""

    medium: AccessMedium
    session_count: int
    total_kwh: Decimal
    total_cost_chf: Decimal
    latest_session: ChargeSession | None


@dataclass(frozen=True)
class HistorySummary:
    """Aggregated summary across private charging sessions and access media."""

    total_sessions: int
    total_kwh: Decimal
    total_cost_chf: Decimal
    latest_session: ChargeSession | None
    latest_session_user: str | None
    per_medium: Mapping[str, AccessMediumTotals]
    sessions: tuple[ChargeSession, ...]

    def user_of(self, session: ChargeSession) -> str | None:
        """Return the label of the RFID chip that paid for a session."""
        return _user_label(
            session, {tag: t.medium for tag, t in self.per_medium.items()}
        )


def _to_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _rappen_to_chf(value: Any) -> Decimal | None:
    rappen = _to_decimal(value)
    if rappen is None:
        return None
    return (rappen / RAPPEN_PER_CHF).normalize()


def _parse_local_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=ZURICH_TZ)
    return parsed


def _parse_unix_timestamp(value: Any) -> datetime | None:
    """Parse a Unix-seconds timestamp from the live-data endpoint."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(value, tz=ZURICH_TZ)
    except (OverflowError, OSError, ValueError):
        return None


def _to_optional_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_charge_box(raw: Mapping[str, Any]) -> ChargeBox:
    connectors = raw.get("connectors") or []
    first_connector: Mapping[str, Any] = connectors[0] if connectors else {}
    connector_id_raw = first_connector.get("connectorId")
    tariff_data = first_connector.get("tariff_data") or {}
    prices = tariff_data.get("prices") or {}
    current_raw = prices.get("current")
    tariff_current = str(current_raw).lower() if current_raw else None

    return ChargeBox(
        charge_box_id=str(raw.get("chargeBoxId", "")),
        name=str(raw.get("chargeBoxName", "")),
        online=bool(raw.get("online", False)),
        connector_status=str(raw.get("connectorStatus", "unknown")),
        charging_process_status=str(raw.get("chargingProcessStatus", "unknown")),
        connector_ocpp_status=(
            str(first_connector["status"]) if first_connector.get("status") else None
        ),
        connector_id=(str(connector_id_raw) if connector_id_raw is not None else None),
        plug_type=str(raw.get("plugType", "unknown")),
        tariff_current=tariff_current,
        tariff_high_chf_per_kwh=_rappen_to_chf(prices.get("high")),
        tariff_low_chf_per_kwh=_rappen_to_chf(prices.get("low")),
    )


def parse_charge_boxes(payload: Mapping[str, Any]) -> tuple[ChargeBox, ...]:
    """Parse charge boxes from /charging-stations/user-charging-stations."""
    data = payload.get("data") or {}
    stations = data.get("charging_stations") or []
    boxes: list[ChargeBox] = []
    for station in stations:
        for raw_box in station.get("chargeBoxes") or []:
            box = _parse_charge_box(raw_box)
            if box.charge_box_id:
                boxes.append(box)
    return tuple(boxes)


def parse_access_media(payload: Mapping[str, Any]) -> tuple[AccessMedium, ...]:
    """Parse RFID access media from /access-mediums/user."""
    data = payload.get("data") or {}
    raw_media = data.get("access_media") or []
    media: list[AccessMedium] = []
    for item in raw_media:
        id_tag = str(item.get("idTag") or "")
        if not id_tag:
            continue
        media.append(
            AccessMedium(
                medium_id=int(item.get("id", 0)),
                id_tag=id_tag,
                serial_id=str(item.get("serialId") or ""),
                label=str(item.get("label") or ""),
                is_locked=bool(item.get("isLocked", False)),
                registration_type=str(item.get("registrationType") or ""),
            )
        )
    return tuple(media)


def _parse_session(raw: Mapping[str, Any]) -> ChargeSession:
    tx_raw = raw.get("transaction_id")
    id_tag_raw = raw.get("id_tag")
    return ChargeSession(
        session_id=int(raw.get("id", 0)),
        transaction_id=int(tx_raw) if tx_raw is not None else None,
        charging_station=str(raw.get("charging_station") or ""),
        start_timestamp=_parse_local_datetime(raw.get("start_timestamp")),
        stop_timestamp=_parse_local_datetime(raw.get("stop_timestamp")),
        total_kwh=_to_decimal(raw.get("total_delivered_kilowatts")) or Decimal("0"),
        high_tariff_kwh=(
            _to_decimal(raw.get("delivered_kilowatts_high_tariff")) or Decimal("0")
        ),
        low_tariff_kwh=(
            _to_decimal(raw.get("delivered_kilowatts_low_tariff")) or Decimal("0")
        ),
        cost_chf=_to_decimal(raw.get("final_charging_cost")),
        id_tag=str(id_tag_raw) if id_tag_raw else None,
    )


def parse_charge_sessions(payload: Mapping[str, Any]) -> tuple[ChargeSession, ...]:
    """Parse private charging sessions from /charges/private-history."""
    data = payload.get("data") or {}
    raw_charges = data.get("charges") or []
    return tuple(_parse_session(item) for item in raw_charges)


def parse_live_session(payload: Mapping[str, Any]) -> LiveChargeSession:
    """Parse the flat /charging-stations/charging-live-data response.

    Unlike the other endpoints this one returns its fields at the top level,
    without a ``data`` wrapper, and ongoing sessions carry nulls for every
    value the backend only finalises after the session stops.
    """
    tariff = payload.get("current_tariff") or {}
    tariff_status_raw = tariff.get("tariff_status")
    id_tag_raw = payload.get("idTag")
    connector_id_raw = payload.get("connectorId")
    return LiveChargeSession(
        transaction_id=_to_optional_int(payload.get("transaction_id")),
        session_id=_to_optional_int(payload.get("id")),
        charge_box_id=str(payload.get("chargeBoxId") or ""),
        connector_id=(str(connector_id_raw) if connector_id_raw is not None else None),
        status=str(payload.get("status") or "unknown"),
        start_timestamp=_parse_unix_timestamp(payload.get("starttimestamp")),
        power_kw=_to_decimal(payload.get("power")),
        charged_kwh=_to_decimal(payload.get("charged_energy")),
        id_tag=str(id_tag_raw) if id_tag_raw else None,
        tariff_status=(str(tariff_status_raw).lower() if tariff_status_raw else None),
        tariff_price_chf_per_kwh=_rappen_to_chf(tariff.get("tariff_price")),
    )


def carry_over_telemetry(
    previous: LiveChargeSession | None,
    current: LiveChargeSession,
) -> LiveChargeSession:
    """Keep the last power and energy of the same session when EKZ omits them.

    The live-data endpoint now and then answers an ongoing session with null
    ``power`` and ``charged_energy`` for a few minutes; without this the
    sensors would drop to unknown until the next complete answer.
    """
    if previous is None or previous.session_id is None:
        return current
    if previous.session_id != current.session_id:
        return current
    return replace(
        current,
        power_kw=_first_known(current.power_kw, previous.power_kw),
        charged_kwh=_first_known(current.charged_kwh, previous.charged_kwh),
    )


@dataclass(frozen=True)
class SessionCost:
    """Running cost of one live session, priced poll by poll."""

    session_id: int
    priced_kwh: Decimal
    cost_chf: Decimal

    def as_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "priced_kwh": str(self.priced_kwh),
            "cost_chf": str(self.cost_chf),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "SessionCost | None":
        session_id = _to_optional_int(raw.get("session_id"))
        priced_kwh = _to_decimal(raw.get("priced_kwh"))
        cost_chf = _to_decimal(raw.get("cost_chf"))
        if session_id is None or priced_kwh is None or cost_chf is None:
            return None
        return cls(session_id, priced_kwh, cost_chf)


def accumulate_session_cost(
    previous: SessionCost | None,
    session: LiveChargeSession,
) -> SessionCost | None:
    """Price the energy charged since the last poll at the tariff now active.

    EKZ reports a session's cost only after it ends and gives no live HT/NT
    split, so each poll's new kWh is priced at that poll's tariff. A poll
    without energy or price leaves the new kWh for the next one.
    """
    if session.session_id is None:
        return None
    base = previous
    if base is None or base.session_id != session.session_id:
        base = SessionCost(session.session_id, Decimal("0"), Decimal("0"))
    kwh = session.charged_kwh
    price = session.tariff_price_chf_per_kwh
    if kwh is None or price is None or kwh <= base.priced_kwh:
        return base
    added = (kwh - base.priced_kwh) * price
    return SessionCost(session.session_id, kwh, base.cost_chf + added)


def _first_known(value: Decimal | None, fallback: Decimal | None) -> Decimal | None:
    return value if value is not None else fallback


def _session_sort_key(session: ChargeSession) -> tuple[datetime, int]:
    anchor = session.start_timestamp or datetime.min.replace(tzinfo=ZURICH_TZ)
    return (anchor, session.session_id)


def _total_cost(sessions: Iterable[ChargeSession]) -> Decimal:
    """Sum the final costs; a session EKZ has not priced yet adds nothing."""
    return sum((s.cost_chf for s in sessions if s.cost_chf is not None), Decimal("0"))


def _user_label(
    session: ChargeSession,
    media_by_tag: Mapping[str, AccessMedium],
) -> str | None:
    if not session.id_tag:
        return None
    medium = media_by_tag.get(session.id_tag)
    return medium.display_name if medium else session.id_tag


def _build_medium_totals(
    medium: AccessMedium,
    sessions: list[ChargeSession],
) -> AccessMediumTotals:
    latest = max(sessions, key=_session_sort_key) if sessions else None
    return AccessMediumTotals(
        medium=medium,
        session_count=len(sessions),
        total_kwh=sum((s.total_kwh for s in sessions), Decimal("0")),
        total_cost_chf=_total_cost(sessions),
        latest_session=latest,
    )


def summarize_history(
    sessions: tuple[ChargeSession, ...],
    access_media: tuple[AccessMedium, ...],
) -> HistorySummary:
    """Aggregate overall and per-RFID-medium totals."""
    media_by_tag = {m.id_tag: m for m in access_media}
    grouped: dict[str, list[ChargeSession]] = {m.id_tag: [] for m in access_media}
    for session in sessions:
        if session.id_tag and session.id_tag in grouped:
            grouped[session.id_tag].append(session)

    per_medium = {
        tag: _build_medium_totals(media_by_tag[tag], items)
        for tag, items in grouped.items()
    }
    latest = max(sessions, key=_session_sort_key) if sessions else None

    return HistorySummary(
        total_sessions=len(sessions),
        total_kwh=sum((s.total_kwh for s in sessions), Decimal("0")),
        total_cost_chf=_total_cost(sessions),
        latest_session=latest,
        latest_session_user=_user_label(latest, media_by_tag) if latest else None,
        per_medium=per_medium,
        sessions=sessions,
    )


def _is_since(session: ChargeSession, since: datetime | None) -> bool:
    if since is None:
        return True
    return session.start_timestamp is not None and session.start_timestamp >= since


def _session_row(session: ChargeSession, user: str | None) -> dict[str, Any]:
    start, stop, cost = (
        session.start_timestamp,
        session.stop_timestamp,
        session.cost_chf,
    )
    return {
        "session_id": session.session_id,
        "charging_station": session.charging_station,
        "user": user,
        "start": start.isoformat() if start else None,
        "stop": stop.isoformat() if stop else None,
        "energy_kwh": float(session.total_kwh),
        "high_tariff_kwh": float(session.high_tariff_kwh),
        "low_tariff_kwh": float(session.low_tariff_kwh),
        "cost_chf": float(cost) if cost is not None else None,
    }


def list_sessions(
    histories: Iterable[HistorySummary],
    since: datetime | None = None,
) -> list[dict[str, Any]]:
    """List the finished sessions as JSON rows, the newest first.

    Two stations of one account share its history, so each session counts once.
    A session EKZ has not priced yet has the cost ``None``, never 0.
    """
    found = {
        session.session_id: (session, history.user_of(session))
        for history in histories
        for session in history.sessions
        if _is_since(session, since)
    }
    ordered = sorted(
        found.values(), key=lambda item: _session_sort_key(item[0]), reverse=True
    )
    return [_session_row(session, user) for session, user in ordered]
