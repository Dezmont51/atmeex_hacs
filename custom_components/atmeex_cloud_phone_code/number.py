import logging

from homeassistant.components.number import NumberEntity
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.const import UnitOfTemperature

from .vendor.atmeexpy.atmeexpy.device import Device
from . import AtmeexDataCoordinator
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities = []
    for device in coordinator.devices:
        entities.append(AtmeexTargetTempNumber(device, coordinator))
        entities.append(AtmeexFanSpeedNumber(device, coordinator))
    async_add_entities(entities)


class AtmeexTargetTempNumber(CoordinatorEntity, NumberEntity):
    _attr_mode = "slider"
    _attr_native_min_value = 10.0
    _attr_native_max_value = 30.0
    _attr_native_step = 0.5
    _attr_icon = "mdi:thermometer"
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, device: Device, coordinator: AtmeexDataCoordinator):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.device = device
        self.coordinator = coordinator

        device_mac = getattr(self.device.model, "mac", None)
        device_id = str(getattr(self.device.model, "id", "unknown"))
        unique_base = (device_mac or device_id)
        self._attr_unique_id = f"{unique_base}_target_temp"
        self._attr_name = "Температура"

        manufacturer = "Atmeex"
        model_name = getattr(self.device.model, "model", None)
        sw_ver = getattr(self.device.model, "fw_ver", None)
        device_name = getattr(self.device.model, "name", None)
        identifier_value = device_mac or f"id-{device_id}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, identifier_value)},
            "manufacturer": manufacturer,
            "model": model_name,
            "name": device_name,
            "sw_version": sw_ver,
        }

        self._update_state()

    @property
    def unit_of_measurement(self) -> str | None:
        # Добавляем явный атрибут unit_of_measurement для совместимости
        return UnitOfTemperature.CELSIUS

    @property
    def native_value(self) -> float | None:
        return self._attr_native_value

    async def async_set_native_value(self, value: float) -> None:
        # конвертируем в формат устройства (десятые, шаг 0.5)
        deci = int(round(value * 10))
        deci = (deci // 5) * 5
        if deci < 100:
            deci = 100
        if deci > 300:
            deci = 300
        await self.device.set_heat_temp(deci)
        await self.coordinator.async_request_refresh()

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same_devices = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same_devices:
            self.device = same_devices[0]
            self._update_state()
        else:
            self._attr_available = False
        self.async_write_ha_state()

    def _update_state(self):
        temp_deci = getattr(self.device.model.settings, "u_temp_room", -1000)
        self._attr_native_value = None if temp_deci <= 0 else temp_deci / 10.0



class AtmeexFanSpeedNumber(CoordinatorEntity, NumberEntity):
    _attr_mode = "slider"
    _attr_native_min_value = 1
    _attr_native_max_value = 7
    _attr_native_step = 1
    _attr_icon = "mdi:fan"

    def __init__(self, device: Device, coordinator: AtmeexDataCoordinator):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.device = device
        self.coordinator = coordinator

        device_mac = getattr(self.device.model, "mac", None)
        device_id = str(getattr(self.device.model, "id", "unknown"))
        unique_base = (device_mac or device_id)
        self._attr_unique_id = f"{unique_base}_fan_speed"
        self._attr_name = "Скорость"

        manufacturer = "Atmeex"
        model_name = getattr(self.device.model, "model", None)
        sw_ver = getattr(self.device.model, "fw_ver", None)
        device_name = getattr(self.device.model, "name", None)
        identifier_value = device_mac or f"id-{device_id}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, identifier_value)},
            "manufacturer": manufacturer,
            "model": model_name,
            "name": device_name,
            "sw_version": sw_ver,
        }

        self._update_state()

    @property
    def native_value(self) -> float | None:
        return self._attr_native_value

    async def async_set_native_value(self, value: float) -> None:
        speed_1_7 = int(round(value))
        if speed_1_7 < 1:
            speed_1_7 = 1
        if speed_1_7 > 7:
            speed_1_7 = 7
        await self.device.set_fan_speed(speed_1_7 - 1)
        await self.coordinator.async_request_refresh()

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same_devices = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same_devices:
            self.device = same_devices[0]
            self._update_state()
        else:
            self._attr_available = False
        self.async_write_ha_state()

    def _update_state(self):
        # внутреннее 0..6 -> 1..7
        self._attr_native_value = int(getattr(self.device.model.settings, "u_fan_speed", 0)) + 1

