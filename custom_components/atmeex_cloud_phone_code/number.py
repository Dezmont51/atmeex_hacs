import logging

from homeassistant.components.number import NumberEntity
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.const import UnitOfTemperature

from .vendor.atmeexpy.atmeexpy.device import Device
from . import AtmeexDataCoordinator, device_info_for
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities = []
    for device in coordinator.devices:
        entities.append(AtmeexTargetTempNumber(device, coordinator))
        entities.append(AtmeexFanSpeedNumber(device, coordinator))
        entities.append(AtmeexHumidifierNumber(device, coordinator))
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
        unique_base = device_mac or device_id
        self._attr_unique_id = f"{unique_base}_target_temp"
        self._attr_name = "Температура"
        self._attr_device_info = device_info_for(device)
        self._update_state()

    @property
    def native_value(self) -> float | None:
        return self._attr_native_value

    async def async_set_native_value(self, value: float) -> None:
        deci = int(round(value * 10))
        deci = max(100, min(300, (deci // 5) * 5))
        await self.device.set_heat_temp(deci)
        self.coordinator.schedule_refresh_after_command()

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same_devices = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same_devices:
            self.device = same_devices[0]
            self._attr_available = True
            self._update_state()
        else:
            self._attr_available = False
        self.async_write_ha_state()

    def _update_state(self):
        settings = self.device.model.settings
        temp_deci = getattr(settings, "u_temp_room", None) if settings is not None else None
        self._attr_native_value = (
            temp_deci / 10.0 if (temp_deci is not None and temp_deci > 0) else None
        )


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
        unique_base = device_mac or device_id
        self._attr_unique_id = f"{unique_base}_fan_speed"
        self._attr_name = "Скорость вентилятора"
        self._attr_device_info = device_info_for(device)
        self._update_state()

    @property
    def native_value(self) -> float | None:
        return self._attr_native_value

    async def async_set_native_value(self, value: float) -> None:
        speed_1_7 = max(1, min(7, int(round(value))))
        await self.device.set_fan_speed(speed_1_7 - 1)
        self.coordinator.schedule_refresh_after_command()

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same_devices = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same_devices:
            self.device = same_devices[0]
            self._attr_available = True
            self._update_state()
        else:
            self._attr_available = False
        self.async_write_ha_state()

    def _update_state(self):
        settings = self.device.model.settings
        raw = getattr(settings, "u_fan_speed", 0) if settings is not None else 0
        self._attr_native_value = int(raw or 0) + 1


class AtmeexHumidifierNumber(CoordinatorEntity, NumberEntity):
    _attr_mode = "slider"
    _attr_native_min_value = 0
    _attr_native_max_value = 3
    _attr_native_step = 1
    _attr_icon = "mdi:water-outline"

    def __init__(self, device: Device, coordinator: AtmeexDataCoordinator):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.device = device
        self.coordinator = coordinator

        device_mac = getattr(self.device.model, "mac", None)
        device_id = str(getattr(self.device.model, "id", "unknown"))
        unique_base = device_mac or device_id
        self._attr_unique_id = f"{unique_base}_humidifier"
        self._attr_name = "Мощность увлажнителя"
        self._attr_device_info = device_info_for(device)
        self._update_state()

    @property
    def native_value(self) -> float | None:
        return self._attr_native_value

    async def async_set_native_value(self, value: float) -> None:
        level = max(0, min(3, int(round(value))))
        await self.device.set_humidifier(level)
        self.coordinator.schedule_refresh_after_command()

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same_devices = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same_devices:
            self.device = same_devices[0]
            self._attr_available = True
            self._update_state()
        else:
            self._attr_available = False
        self.async_write_ha_state()

    def _update_state(self):
        settings = self.device.model.settings
        raw = getattr(settings, "u_hum_stg", 0) if settings is not None else 0
        self._attr_native_value = int(raw or 0)
