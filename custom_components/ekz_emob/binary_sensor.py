"""Binary sensors for EKZ E-Mobilität charge boxes."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EkzEmobConfigEntry
from .const import DOMAIN
from .coordinator import EkzStationCoordinator
from .models import ChargeBox


def build_device_info(box: ChargeBox) -> DeviceInfo:
    """Build shared DeviceInfo for a charge box."""
    return DeviceInfo(
        identifiers={(DOMAIN, box.charge_box_id)},
        name=box.name or box.charge_box_id,
        manufacturer="EKZ E-Mobilität",
        model=box.plug_type,
    )


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: EkzEmobConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up binary sensors for each assigned charge box."""
    coordinator = entry.runtime_data.station_coordinator
    entities: list[BinarySensorEntity] = [
        EkzChargeBoxOnlineSensor(coordinator, box_id) for box_id in coordinator.data
    ]
    entities.extend(
        EkzChargingSensor(coordinator, box_id) for box_id in coordinator.data
    )
    async_add_entities(entities)


class EkzChargeBoxOnlineSensor(
    CoordinatorEntity[EkzStationCoordinator],
    BinarySensorEntity,
):
    """Connectivity sensor reporting whether the charge box is online."""

    _attr_has_entity_name = True
    _attr_name = "Online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: EkzStationCoordinator, box_id: str) -> None:
        super().__init__(coordinator)
        self._box_id = box_id
        self._attr_unique_id = f"{box_id}_online"

    @property
    def _box(self) -> ChargeBox | None:
        return self.coordinator.data.get(self._box_id)

    @property
    def device_info(self) -> DeviceInfo | None:
        box = self._box
        return build_device_info(box) if box else None

    @property
    def is_on(self) -> bool | None:
        box = self._box
        return box.online if box else None


class EkzChargingSensor(
    CoordinatorEntity[EkzStationCoordinator],
    BinarySensorEntity,
):
    """Whether a charging session is currently active on the charge box."""

    _attr_has_entity_name = True
    _attr_name = "Charging"
    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING

    def __init__(self, coordinator: EkzStationCoordinator, box_id: str) -> None:
        super().__init__(coordinator)
        self._box_id = box_id
        self._attr_unique_id = f"{box_id}_charging"

    @property
    def _box(self) -> ChargeBox | None:
        return self.coordinator.data.get(self._box_id)

    @property
    def device_info(self) -> DeviceInfo | None:
        box = self._box
        return build_device_info(box) if box else None

    @property
    def is_on(self) -> bool | None:
        box = self._box
        if box is None:
            return None
        return box.charging_process_status.lower() == "active"
