import logging

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import AtmeexDataCoordinator, device_info_for
from .const import DOMAIN
from .vendor.atmeexpy.atmeexpy.device import Device

_LOGGER = logging.getLogger(__name__)

MODE_OPTIONS = [
    "Приточная вентиляция",
    "Рециркуляция",
    "Смешанный режим",
    "Приточный клапан",
    "Выкл",
]


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities: list[SelectEntity] = [
        AtmeexModeSelect(device, coordinator) for device in coordinator.devices
    ]
    async_add_entities(entities)


class AtmeexModeSelect(CoordinatorEntity, SelectEntity):
    _attr_options = MODE_OPTIONS
    _attr_icon = "mdi:air-purifier"

    def __init__(self, device: Device, coordinator: AtmeexDataCoordinator):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.device = device
        self.coordinator = coordinator

        device_mac = getattr(self.device.model, "mac", None)
        device_id = str(getattr(self.device.model, "id", "unknown"))
        unique_base = device_mac or device_id
        self._attr_unique_id = f"{unique_base}_mode"
        device_name = getattr(device.model, "name", None)
        self._attr_name = f"{device_name or 'Бризер'} Режим работы"
        self._attr_device_info = device_info_for(device)
        self._update_state()

    @property
    def current_option(self) -> str | None:
        return self._attr_current_option

    async def async_select_option(self, option: str) -> None:
        if option == "Приточная вентиляция":
            await self.device.enable_supply_mode()
        elif option == "Рециркуляция":
            await self.device.enable_recirculation()
        elif option == "Смешанный режим":
            await self.device.enable_recuperation()
        elif option == "Приточный клапан":
            await self.device.enable_passive_ventilation()
        elif option == "Выкл":
            await self.device.set_power_and_damp(False, 2)
        else:
            _LOGGER.warning("Unknown mode option: %s", option)
            return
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
        if settings is None:
            self._attr_current_option = None
            return
        pwr = bool(getattr(settings, "u_pwr_on", False))
        damp = getattr(settings, "u_damp_pos", 2)
        if not pwr:
            self._attr_current_option = "Приточный клапан" if damp == 0 else "Выкл"
        elif damp == 0:
            self._attr_current_option = "Приточная вентиляция"
        elif damp == 1:
            self._attr_current_option = "Смешанный режим"
        elif damp == 2:
            self._attr_current_option = "Рециркуляция"
        else:
            self._attr_current_option = None
