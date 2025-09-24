import logging

from homeassistant.components.climate import ClimateEntity, HVACMode, ClimateEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PRECISION_WHOLE, UnitOfTemperature, ATTR_TEMPERATURE
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .vendor.atmeexpy.atmeexpy.device import Device

from . import AtmeexDataCoordinator

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]

    async_add_entities([AtmeexClimateEntity(device, coordinator) for device in coordinator.devices])

class AtmeexClimateEntity(CoordinatorEntity, ClimateEntity):

    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.FAN_ONLY, HVACMode.OFF]
    _attr_min_temp = 10
    _attr_max_temp = 30
    _attr_fan_modes = ["1", "2", "3", "4", "5", "6", "7"]
    _attr_precision = PRECISION_WHOLE
    _attr_target_temperature_step = 0.5
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.FAN_MODE
        | ClimateEntityFeature.PRESET_MODE
    )
    _attr_preset_modes = [
        "Приточная вентиляция",
        "Рекуперация",
        "Смешанный",
        "Приточный клапан",
    ]
    _attr_icon = 'mdi:air-purifier'
    _attr_fan_mode: int


    def __init__(self, device: Device, coordinator: AtmeexDataCoordinator):
        CoordinatorEntity.__init__(self, coordinator=coordinator)

        self.coordinator = coordinator
        self.device = device

        # Формируем стабильные идентификаторы
        device_mac = getattr(self.device.model, "mac", None)
        device_id = str(getattr(self.device.model, "id", "unknown"))
        unique_base = (device_mac or device_id)
        self._attr_unique_id = f"{unique_base}_climate"

        # Привязка к устройству в реестре устройств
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

        self._last_mode = None
        self._update_state()

    def _device_to_temp(self, value: int | None) -> float | None:
        """Конвертировать температуру из девайсного формата (десятые градуса) в °C.
        -1000 означает режим без нагрева (нет целевой температуры)."""
        if value is None or value <= 0:
            return None
        return value / 10.0

    def _temp_to_device(self, temperature_c: float) -> int:
        """Конвертировать температуру из °C в формат устройства (десятые градуса),
        с шагом 0.5°C и границами 10..30°C."""
        # Границы
        clamped = min(max(temperature_c, 10.0), 30.0)
        # до десятых
        deci = int(round(clamped * 10))
        # привести к кратности 5 (шаг 0.5°C)
        deci = (deci // 5) * 5
        # финальная проверка
        if deci < 100:
            deci = 100
        if deci > 300:
            deci = 300
        return deci

    async def async_set_hvac_mode(self, hvac_mode: HVACMode):
        """Set hvac mode."""
        _LOGGER.info("Need to set mode to %s, current mode is %s", hvac_mode, self.hvac_mode)
        if self.hvac_mode == hvac_mode:
            # Do nothing if mode is same
            _LOGGER.debug(f"{self.name} is asked for mode {hvac_mode}, but it is already in {self.hvac_mode}. Do "
                          f"nothing.")
            pass
        elif hvac_mode == HVACMode.OFF:
            self._last_mode = self.hvac_mode
            await self.device.set_power(False)
        elif hvac_mode == HVACMode.HEAT:
            saved_target_temp = self.target_temperature

            if self.hvac_mode == HVACMode.OFF:
                await self.device.set_power(True)

            # если не задана, выберем 20.0°C по умолчанию
            target = saved_target_temp if saved_target_temp is not None else 20.0
            await self.device.set_heat_temp(self._temp_to_device(target))
        elif hvac_mode == HVACMode.FAN_ONLY:
            if self.hvac_mode == HVACMode.OFF:
                await self.device.set_power(True)

            await self.device.set_heat_temp(-1000)
        else:
            _LOGGER.error("Unrecognized hvac mode: %s", hvac_mode)
            return

        await self.coordinator.async_request_refresh()

    async def async_set_fan_mode(self, fan_mode: str):
        await self.device.set_fan_speed(int(fan_mode)-1)

    async def async_set_temperature(self, **kwargs):
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        await self.device.set_heat_temp(self._temp_to_device(float(temperature)))

    @property
    def preset_mode(self) -> str | None:
        settings = self.device.model.settings
        if not getattr(settings, "u_pwr_on", False):
            return "Приточный клапан"
        damp = getattr(settings, "u_damp_pos", 0)
        if damp == 0:
            return "Приточная вентиляция"
        if damp == 1:
            return "Смешанный"
        if damp == 2:
            return "Рекуперация"
        return None

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode == "Приточная вентиляция":
            await self.device.enable_supply_mode()
        elif preset_mode == "Рекуперация":
            await self.device.enable_recuperation()
        elif preset_mode == "Смешанный":
            await self.device.enable_recuperation()  # заменить, если появится отдельный mixed
        elif preset_mode == "Приточный клапан":
            await self.device.enable_passive_ventilation()
        else:
            _LOGGER.warning("Unknown preset_mode: %s", preset_mode)
            return
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self):
        if self.hvac_mode != HVACMode.OFF:
            # do nothing if we already working
            pass
        elif self._last_mode is None:
            await self.async_set_hvac_mode(HVACMode.FAN_ONLY)
        else:
            await self.async_set_hvac_mode(self._last_mode)

    async def async_turn_off(self):
        _LOGGER.debug(f"Turning off from {self.hvac_mode}")
        await self.async_set_hvac_mode(HVACMode.OFF)

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same_devices = [d for d in self.coordinator.devices if d.model.id == device_id]

        if len(same_devices) == 0:
            self._attr_available = False
        else:
            self.device = same_devices[0]
            self._update_state()

        self.async_write_ha_state()

    def _update_state(self):
        self._attr_fan_mode = str(self.device.model.settings.u_fan_speed+1)
        self._attr_hvac_mode = HVACMode.OFF if not self.device.model.settings.u_pwr_on else \
            HVACMode.HEAT if self.device.model.settings.u_temp_room > 0 else HVACMode.FAN_ONLY
        self._attr_target_temperature = self._device_to_temp(self.device.model.settings.u_temp_room)

