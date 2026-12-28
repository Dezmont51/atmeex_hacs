from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import AtmeexDataCoordinator, device_info_for
from .const import DOMAIN
from .vendor.atmeexpy.atmeexpy.device import Device

SENSORS = (
    ("temp_room", "Температура в комнате", SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS, 10.0, "mdi:home-thermometer"),
    ("temp_in", "Температура притока", SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS, 10.0, "mdi:thermometer-lines"),
    ("hum_room", "Влажность", SensorDeviceClass.HUMIDITY, PERCENTAGE, 1.0, "mdi:water-percent"),
)


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities = []
    for device in coordinator.devices:
        for key, name, dev_class, unit, divisor, icon in SENSORS:
            entities.append(
                AtmeexConditionSensor(device, coordinator, key, name, dev_class, unit, divisor, icon)
            )
    async_add_entities(entities)


class AtmeexConditionSensor(CoordinatorEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        device: Device,
        coordinator: AtmeexDataCoordinator,
        key: str,
        name: str,
        dev_class: SensorDeviceClass,
        unit: str,
        divisor: float,
        icon: str,
    ):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.device = device
        self.coordinator = coordinator
        self._key = key
        self._divisor = divisor
        device_mac = getattr(device.model, "mac", None)
        device_id = str(getattr(device.model, "id", "unknown"))
        unique_base = device_mac or device_id
        self._attr_unique_id = f"{unique_base}_sensor_{key}"
        self._attr_name = name
        self._attr_device_class = dev_class
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        self._attr_device_info = device_info_for(device)
        self._update_state()

    def _update_state(self):
        cond = getattr(self.device.model, "condition", None)
        raw = getattr(cond, self._key, None) if cond is not None else None
        self._attr_native_value = (
            round(raw / self._divisor, 1) if raw is not None else None
        )

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same:
            self.device = same[0]
            self._attr_available = True
            self._update_state()
        else:
            self._attr_available = False
        self.async_write_ha_state()
