import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import AtmeexDataCoordinator, device_info_for
from .const import DOMAIN
from .vendor.atmeexpy.atmeexpy.device import Device

_LOGGER = logging.getLogger(__name__)


SWITCHES = (
    ("supply_mode", "Приточная вентиляция", "mdi:arrow-right"),
    ("recirculation", "Рециркуляция", "mdi:autorenew"),
    ("mixed_mode", "Смешанный режим", "mdi:sync"),
    ("supply_valve", "Приточный клапан", "mdi:weather-windy"),
    ("power", "Вкл/Выкл", "mdi:power"),
)


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities: list[SwitchEntity] = []
    for device in coordinator.devices:
        for key, title, icon in SWITCHES:
            entities.append(AtmeexModeSwitch(device, coordinator, key, title, icon))
    async_add_entities(entities)


class AtmeexModeSwitch(CoordinatorEntity, SwitchEntity):
    def __init__(
        self,
        device: Device,
        coordinator: AtmeexDataCoordinator,
        key: str,
        title: str,
        icon: str,
    ):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.device = device
        self.coordinator = coordinator
        self._key = key
        device_name = getattr(device.model, "name", None)
        self._attr_name = f"{device_name or 'Бризер'} {title}"
        self._attr_icon = icon
        device_mac = getattr(self.device.model, "mac", None)
        device_id = str(getattr(self.device.model, "id", "unknown"))
        unique_base = device_mac or device_id
        self._attr_unique_id = f"{unique_base}_switch_{key}"
        self._attr_device_info = device_info_for(device)

    @property
    def is_on(self) -> bool:
        settings = self.device.model.settings
        if settings is None:
            return False
        pwr = bool(getattr(settings, "u_pwr_on", False))
        damp = getattr(settings, "u_damp_pos", 2)
        if self._key == "supply_mode":
            return pwr and damp == 0
        if self._key == "recirculation":
            return pwr and damp == 2
        if self._key == "mixed_mode":
            return pwr and damp == 1
        if self._key == "supply_valve":
            return (not pwr) and damp == 0
        if self._key == "power":
            return pwr
        return False

    async def async_turn_on(self, **kwargs) -> None:
        dev_id = str(getattr(self.device.model, "id", "unknown"))
        if self._key == "supply_mode":
            await self.device.enable_supply_mode()
        elif self._key == "recirculation":
            await self.device.enable_recirculation()
        elif self._key == "mixed_mode":
            await self.device.enable_recuperation()
        elif self._key == "supply_valve":
            await self.device.enable_passive_ventilation()
        elif self._key == "power":
            last_damp = self.coordinator.get_last_active_damp(dev_id)
            await self.device.set_power_and_damp(True, last_damp)

        self.coordinator.schedule_refresh_after_command()

    async def async_turn_off(self, **kwargs) -> None:
        await self.device.set_power_and_damp(False, 2)
        self.coordinator.schedule_refresh_after_command()

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same:
            self.device = same[0]
            self._attr_available = True
        else:
            self._attr_available = False
        self.async_write_ha_state()
