import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import AtmeexDataCoordinator
from .const import DOMAIN
from .vendor.atmeexpy.atmeexpy.device import Device

_LOGGER = logging.getLogger(__name__)


SWITCHES = (
    ("supply_mode", "Приточная вентиляция"),
    ("recirculation", "Рециркуляция"),
    ("mixed_mode", "Смешанный режим"),
    ("supply_valve", "Приточный клапан"),
    ("power", "Вкл/Выкл"),
)


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities: list[SwitchEntity] = []
    for device in coordinator.devices:
        for key, title in SWITCHES:
            entities.append(AtmeexModeSwitch(device, coordinator, key, title))
    async_add_entities(entities)


class AtmeexModeSwitch(CoordinatorEntity, SwitchEntity):
    def __init__(self, device: Device, coordinator: AtmeexDataCoordinator, key: str, title: str):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.device = device
        self.coordinator = coordinator
        self._key = key
        device_name = getattr(device.model, 'name', None)
        self._attr_name = f"{device_name or 'Бризер'} {title}"
        device_mac = getattr(self.device.model, "mac", None)
        device_id = str(getattr(self.device.model, "id", "unknown"))
        unique_base = (device_mac or device_id)
        self._attr_unique_id = f"{unique_base}_switch_{key}"
        identifier_value = device_mac or f"id-{device_id}"
        manufacturer = "Atmeex"
        model_name = getattr(self.device.model, "model", None)
        sw_ver = getattr(self.device.model, "fw_ver", None)
        self._attr_device_info = {
            "identifiers": {(DOMAIN, identifier_value)},
            "manufacturer": manufacturer,
            "model": model_name,
            "name": device_name,
            "sw_version": sw_ver,
        }

    @property
    def is_on(self) -> bool:
        damp = int(getattr(self.device.model.settings, "u_damp_pos", 2))
        if self._key == "supply_mode":
            return bool(self.device.model.settings.u_pwr_on and damp == 0)
        if self._key == "recirculation":
            return bool(damp == 2)
        if self._key == "mixed_mode":
            return bool(self.device.model.settings.u_pwr_on and damp == 1)
        if self._key == "supply_valve":
            return damp == 0 and not self.device.model.settings.u_pwr_on
        if self._key == "power":
            return bool(self.device.model.settings.u_pwr_on)
        return False

    async def async_turn_on(self, **kwargs) -> None:
        last_speed = int(getattr(self.device.model.settings, "u_fan_speed", 0))
        last_temp = int(getattr(self.device.model.settings, "u_temp_room", -1000) or -1000)
        dev_id = str(getattr(self.device.model, "id", "unknown"))
        last_nonzero_damp = int(self.coordinator.last_nonzero_damp.get(dev_id, 1) or 1)
        last_nonzero_damp = (lambda v: 2 if v is None else int(v))(self.coordinator.last_nonzero_damp.get(dev_id))
        if self._key == "supply_mode":
            await self.device.enable_supply_mode()
            await self.device.set_fan_speed(last_speed)
            await self.device.set_heat_temp(last_temp if last_temp > 0 else -1000)
        elif self._key == "recirculation":
            await self.device.enable_recirculation()
            await self.device.set_fan_speed(last_speed)
            await self.device.set_heat_temp(last_temp if last_temp > 0 else -1000)
        elif self._key == "mixed_mode":
            await self.device.enable_recuperation()
            await self.device.set_fan_speed(last_speed)
            await self.device.set_heat_temp(last_temp if last_temp > 0 else -1000)
        elif self._key == "supply_valve":
            await self.device.set_fan_speed(0)
            await self.device.set_power(False)
            await self.device.open_supply_valve()
        elif self._key == "power":
            # Включаем питание и восстанавливаем состояние
            await self.device.set_power(True)
            # Восстановим последнюю ненулевую заслонку (1 или 2)
            if last_nonzero_damp == 1:
                await self.device.enable_recuperation()
            elif last_nonzero_damp == 2:
                await self.device.enable_recirculation()
            else:
                await self.device.enable_supply_mode()
           #await self.device.set_fan_speed(last_speed)
            #await self.device.set_heat_temp(last_temp if last_temp > 0 else -1000)

        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        if self._key in {"supply_mode", "recirculation", "mixed_mode", "power"}:
            await self.device.set_power(False)
        elif self._key == "supply_valve":
            await self.device.close_supply_valve()
        await self.coordinator.async_request_refresh()

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same:
            self.device = same[0]
        else:
            self._attr_available = False
        self.async_write_ha_state()


