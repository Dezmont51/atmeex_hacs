import logging

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .vendor.atmeexpy.atmeexpy.device import Device
from . import AtmeexDataCoordinator

_LOGGER = logging.getLogger(__name__)

# Совместимость с разными версиями HA: SET_PERCENTAGE может отсутствовать
try:
    _PERCENT_FEATURE = FanEntityFeature.SET_PERCENTAGE  # новый API
except Exception:  # AttributeError в старых версиях
    _PERCENT_FEATURE = getattr(FanEntityFeature, "SET_SPEED", 0)  # старый API

_TURN_ON_FEATURE = getattr(FanEntityFeature, "TURN_ON", 0)
_TURN_OFF_FEATURE = getattr(FanEntityFeature, "TURN_OFF", 0)


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities = [AtmeexFanEntity(device, coordinator) for device in coordinator.devices]
    async_add_entities(entities)


class AtmeexFanEntity(CoordinatorEntity, FanEntity):
    _attr_icon = "mdi:air-purifier"
    _attr_supported_features = (_PERCENT_FEATURE | _TURN_ON_FEATURE | _TURN_OFF_FEATURE)
    _attr_percentage_step = 100 / 7

    def __init__(self, device: Device, coordinator: AtmeexDataCoordinator):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.coordinator = coordinator
        self.device = device

        device_mac = getattr(self.device.model, "mac", None)
        device_id = str(getattr(self.device.model, "id", "unknown"))
        unique_base = (device_mac or device_id)
        self._attr_unique_id = f"{unique_base}_fan"
        device_name = getattr(self.device.model, "name", None)
        self._attr_name = device_name or "Бризер"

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
    def is_on(self) -> bool | None:
        return bool(self.device.model.settings.u_pwr_on)

    @property
    def percentage(self) -> int | None:
        # скорость 0..6 -> 1..7 -> процент
        speed = int(getattr(self.device.model.settings, "u_fan_speed", 0)) + 1
        return round(speed * (100 / 7))

    async def async_set_percentage(self, percentage: int) -> None:
        # конвертируем 0..100 в 1..7 и далее 0..6
        percentage = max(0, min(100, int(percentage)))
        speed_1_7 = max(1, min(7, round(percentage / (100 / 7))))
        # Включаем питание, если было выключено
        if not self.device.model.settings.u_pwr_on:
            await self.device.set_power(True)
        await self.device.set_fan_speed(speed_1_7 - 1)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, *args, **kwargs) -> None:
        # Совместимость: извлечём желаемый процент из kwargs если он есть
        desired_pct = kwargs.get("percentage")
        if desired_pct is None:
            # в старых версиях может приходить speed (строковый режим), игнорируем и используем текущее
            # также HA мог передавать процент позиционным аргументом
            if args and isinstance(args[0], (int, float)):
                desired_pct = int(args[0])
            else:
                desired_pct = self.percentage or round(100 / 7)

        # Включаем питание
        if not self.device.model.settings.u_pwr_on:
            await self.device.set_power(True)

        # Восстановим последнюю логику режима по целевой температуре
        temp_deci = int(getattr(self.device.model.settings, "u_temp_room", -1000) or -1000)
        if temp_deci > 0:
            await self.device.set_heat_temp(temp_deci)
        else:
            await self.device.set_heat_temp(-1000)

        await self.async_set_percentage(int(desired_pct))

    async def async_turn_off(self, **kwargs) -> None:
        await self.device.set_power(False)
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
        pass