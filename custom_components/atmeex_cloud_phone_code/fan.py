import logging

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .vendor.atmeexpy.atmeexpy.device import Device
from . import AtmeexDataCoordinator, device_info_for

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities = [AtmeexFanEntity(device, coordinator) for device in coordinator.devices]
    async_add_entities(entities)


class AtmeexFanEntity(CoordinatorEntity, FanEntity):
    _attr_icon = "mdi:air-purifier"
    _attr_supported_features = (
        FanEntityFeature.SET_SPEED
        | FanEntityFeature.TURN_ON
        | FanEntityFeature.TURN_OFF
    )
    _attr_percentage_step = 100 / 7

    def __init__(self, device: Device, coordinator: AtmeexDataCoordinator):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.coordinator = coordinator
        self.device = device

        device_mac = getattr(self.device.model, "mac", None)
        device_id = str(getattr(self.device.model, "id", "unknown"))
        unique_base = device_mac or device_id
        self._attr_unique_id = f"{unique_base}_fan"
        self._attr_name = getattr(self.device.model, "name", None) or "Бризер"
        self._attr_device_info = device_info_for(device)

    @property
    def is_on(self) -> bool | None:
        settings = self.device.model.settings
        return bool(settings.u_pwr_on) if settings is not None else False

    @property
    def percentage(self) -> int | None:
        settings = self.device.model.settings
        if settings is None or not getattr(settings, "u_pwr_on", False):
            return 0
        speed = int(getattr(settings, "u_fan_speed", 0) or 0) + 1
        return round(speed * (100 / 7))

    async def async_set_percentage(self, percentage: int) -> None:
        percentage = max(0, min(100, int(percentage)))
        if percentage == 0:
            await self.device.set_power_and_damp(False, 2)
        else:
            speed_0_6 = max(0, min(6, round(percentage / (100 / 7)) - 1))
            settings = self.device.model.settings
            if not (settings and getattr(settings, "u_pwr_on", False)):
                last_damp = self.coordinator.get_last_active_damp(str(self.device.model.id))
                await self.device.set_params(
                    u_pwr_on=True, u_damp_pos=last_damp, u_fan_speed=speed_0_6
                )
            else:
                await self.device.set_fan_speed(speed_0_6)
        self.coordinator.schedule_refresh_after_command()

    async def async_turn_on(self, percentage: int | None = None, preset_mode: str | None = None, **kwargs) -> None:
        last_damp = self.coordinator.get_last_active_damp(str(self.device.model.id))
        if percentage is not None and percentage > 0:
            speed_0_6 = max(0, min(6, round(int(percentage) / (100 / 7)) - 1))
            await self.device.set_params(
                u_pwr_on=True, u_damp_pos=last_damp, u_fan_speed=speed_0_6
            )
        else:
            await self.device.set_power_and_damp(True, last_damp)
        self.coordinator.schedule_refresh_after_command()

    async def async_turn_off(self, **kwargs) -> None:
        await self.device.set_power_and_damp(False, 2)
        self.coordinator.schedule_refresh_after_command()

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same_devices = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same_devices:
            self.device = same_devices[0]
            self._attr_available = True
        else:
            self._attr_available = False
        self.async_write_ha_state()
