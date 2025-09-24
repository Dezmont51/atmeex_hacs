import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.components.fan import (
    FanEntity,
    FanEntityFeature,
)
from homeassistant.util.percentage import (
    percentage_to_ranged_value,
    ranged_value_to_percentage,
)

from .const import DOMAIN
from .vendor.atmeexpy.atmeexpy.device import Device
from . import AtmeexDataCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities = [AtmeexFanEntity(device, coordinator) for device in coordinator.devices]
    async_add_entities(entities)


class AtmeexFanEntity(CoordinatorEntity, FanEntity):
    _attr_supported_features = FanEntityFeature.PRESET_MODE | FanEntityFeature.SET_SPEED
    # Лейблы на русском/английском зависят от локали UI; для простоты используем RU по ТЗ
    _attr_preset_modes = [
        "Приточная вентиляция",
        "Рекуперация",
        "Смешанный",
        "Приточный клапан",
    ]

    def __init__(self, device: Device, coordinator: AtmeexDataCoordinator):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.device = device
        self.coordinator = coordinator

        device_mac = getattr(self.device.model, "mac", None)
        device_id = str(getattr(self.device.model, "id", "unknown"))
        unique_base = (device_mac or device_id)
        self._attr_unique_id = f"{unique_base}_fan"
        self._attr_name = getattr(self.device.model, "name", "Atmeex")

        manufacturer = "Atmeex"
        model_name = getattr(self.device.model, "model", None)
        sw_ver = getattr(self.device.model, "fw_ver", None)
        identifier_value = device_mac or f"id-{device_id}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, identifier_value)},
            "manufacturer": manufacturer,
            "model": model_name,
            "name": self._attr_name,
            "sw_version": sw_ver,
        }

        self._speed_min = 1
        self._speed_max = 7
        self._update_state()

    # ---------- FanEntity contract ----------
    @property
    def is_on(self) -> bool:
        return bool(getattr(self.device.model.settings, "u_pwr_on", False))

    @property
    def percentage(self) -> int | None:
        # u_fan_speed: 0..6 → отображаем 1..7 как проценты
        raw = getattr(self.device.model.settings, "u_fan_speed", 0)
        level = int(raw) + 1
        return ranged_value_to_percentage((self._speed_min, self._speed_max), level)

    @property
    def preset_mode(self) -> str | None:
        settings = self.device.model.settings
        if not getattr(settings, "u_pwr_on", False):
            return "Приточный клапан"  # пассивный клапан
        damp = getattr(settings, "u_damp_pos", 0)
        if damp == 0:
            return "Приточная вентиляция"
        if damp == 1:
            return "Смешанный"  # смешанный (устройство трактует как 1)
        if damp == 2:
            return "Рекуперация"
        return None

    async def async_set_percentage(self, percentage: int) -> None:
        if percentage is None:
            return
        if percentage == 0:
            await self.async_turn_off()
            return
        level = int(round(percentage_to_ranged_value((self._speed_min, self._speed_max), percentage)))
        # у девайса 0..6, поэтому -1
        await self.device.set_fan_speed(level - 1)
        await self.coordinator.async_request_refresh()

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode == "Приточная вентиляция":
            await self.device.enable_supply_mode()
        elif preset_mode == "Рекуперация":
            await self.device.enable_recuperation()
        elif preset_mode == "Смешанный":
            await self.device.enable_recuperation()  # заменить, если появится отдельный API
        elif preset_mode == "Приточный клапан":
            await self.device.enable_passive_ventilation()
        else:
            _LOGGER.warning("Unknown preset_mode: %s", preset_mode)
            return
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, percentage: int | None = None, **kwargs) -> None:
        if not self.is_on:
            await self.device.set_power(True)
        if percentage is not None:
            await self.async_set_percentage(percentage)
        else:
            # если скорость не указана, оставим текущую
            await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        await self.device.set_power(False)
        await self.coordinator.async_request_refresh()

    # ---------- Coordinator updates ----------
    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same_devices = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same_devices:
            self.device = same_devices[0]
            self._update_state()
        else:
            self._attr_available = False
        self.async_write_ha_state()

    def _update_state(self) -> None:
        # nothing cached; свойства читают из модели напрямую
        pass