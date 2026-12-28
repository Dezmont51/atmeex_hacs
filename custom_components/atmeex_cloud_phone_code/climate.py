import logging

from homeassistant.components.climate import ClimateEntity, HVACMode, ClimateEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PRECISION_HALVES, UnitOfTemperature, ATTR_TEMPERATURE
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .vendor.atmeexpy.atmeexpy.device import Device
from . import AtmeexDataCoordinator, device_info_for
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    async_add_entities(
        [AtmeexClimateEntity(device, coordinator) for device in coordinator.devices]
    )


class AtmeexClimateEntity(CoordinatorEntity, ClimateEntity):
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.FAN_ONLY, HVACMode.OFF]
    _attr_min_temp = 10.0
    _attr_max_temp = 30.0
    _attr_fan_modes = ["1", "2", "3", "4", "5", "6", "7"]
    _attr_precision = PRECISION_HALVES
    _attr_target_temperature_step = 0.5
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.FAN_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    _attr_icon = "mdi:air-purifier"

    def __init__(self, device: Device, coordinator: AtmeexDataCoordinator):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.coordinator = coordinator
        self.device = device
        self._attr_unique_id = f"{DOMAIN}_climate_{self.device.model.id}"
        self._attr_device_info = device_info_for(device)
        device_name = getattr(self.device.model, "name", None)
        if device_name:
            self._attr_name = device_name
        self._last_damp = None
        self._update_state()

    def _active_damp(self) -> int:
        settings = self.device.model.settings
        if settings and getattr(settings, "u_pwr_on", False):
            d = getattr(settings, "u_damp_pos", None)
            if d in (0, 1, 2):
                return d
        return self.coordinator.get_last_active_damp(str(self.device.model.id))

    async def async_set_hvac_mode(self, hvac_mode: HVACMode):
        if hvac_mode == HVACMode.OFF:
            await self.device.set_power_and_damp(False, 2)
        elif hvac_mode == HVACMode.HEAT:
            damp = self._active_damp()
            target_c = self._attr_native_target_temperature
            deci = int(round((target_c if target_c and target_c >= 10 else 20.0) * 10))
            deci = max(100, min(300, (deci // 5) * 5))
            await self.device.set_params(u_pwr_on=True, u_damp_pos=damp, u_temp_room=deci)
        elif hvac_mode == HVACMode.FAN_ONLY:
            # Atmeex API currently rejects u_temp_room=-1000 with HTTP 422, so we turn on
            # preserving current damper without sending an invalid u_temp_room.
            damp = self._active_damp()
            await self.device.set_power_and_damp(True, damp)
        else:
            _LOGGER.error("Unrecognized hvac mode: %s", hvac_mode)
            return

        self.coordinator.schedule_refresh_after_command()

    async def async_set_fan_mode(self, fan_mode: str):
        speed_0_6 = max(0, min(6, int(fan_mode) - 1))
        await self.device.set_fan_speed(speed_0_6)
        self.coordinator.schedule_refresh_after_command()

    async def async_set_temperature(self, **kwargs):
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        deci = int(round(float(temperature) * 10))
        deci = max(100, min(300, (deci // 5) * 5))
        await self.device.set_heat_temp(deci)
        self.coordinator.schedule_refresh_after_command()

    async def async_turn_on(self):
        await self.device.set_power_and_damp(True, self._active_damp())
        self.coordinator.schedule_refresh_after_command()

    async def async_turn_off(self):
        await self.device.set_power_and_damp(False, 2)
        self.coordinator.schedule_refresh_after_command()

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same_devices = [d for d in self.coordinator.devices if d.model.id == device_id]
        if not same_devices:
            self._attr_available = False
        else:
            self.device = same_devices[0]
            self._attr_available = True
            self._update_state()
        self.async_write_ha_state()

    def _update_state(self):
        settings = self.device.model.settings
        cond = getattr(self.device.model, "condition", None)

        if settings is not None:
            self._attr_fan_mode = str(int(getattr(settings, "u_fan_speed", 0) or 0) + 1)
            raw_temp = getattr(settings, "u_temp_room", None)
            self._attr_native_target_temperature = (
                raw_temp / 10.0 if (raw_temp is not None and raw_temp > 0) else None
            )
            pwr = bool(getattr(settings, "u_pwr_on", False))
            self._attr_hvac_mode = (
                HVACMode.OFF
                if not pwr
                else (HVACMode.HEAT if (raw_temp is not None and raw_temp > 0) else HVACMode.FAN_ONLY)
            )
        else:
            self._attr_hvac_mode = None

        if cond is not None:
            temp_room = getattr(cond, "temp_room", None)
            self._attr_native_current_temperature = (
                temp_room / 10.0 if temp_room is not None else None
            )
            self._attr_current_humidity = getattr(cond, "hum_room", None)
