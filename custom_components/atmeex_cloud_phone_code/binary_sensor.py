from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import AtmeexDataCoordinator, device_info_for
from .const import DOMAIN
from .vendor.atmeexpy.atmeexpy.device import Device


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities = []
    for device in coordinator.devices:
        entities.append(AtmeexNoWaterBinarySensor(device, coordinator))
        entities.append(AtmeexOnlineBinarySensor(device, coordinator))
    async_add_entities(entities)


class AtmeexNoWaterBinarySensor(CoordinatorEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:water-off"

    def __init__(self, device: Device, coordinator: AtmeexDataCoordinator):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.device = device
        self.coordinator = coordinator
        device_mac = getattr(device.model, "mac", None)
        device_id = str(getattr(device.model, "id", "unknown"))
        self._attr_unique_id = f"{device_mac or device_id}_binary_no_water"
        self._attr_name = "Нет воды"
        self._attr_device_info = device_info_for(device)

    @property
    def is_on(self) -> bool | None:
        cond = getattr(self.device.model, "condition", None)
        if cond is None or getattr(cond, "no_water", None) is None:
            return None
        return bool(cond.no_water)

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same:
            self.device = same[0]
            self._attr_available = True
        else:
            self._attr_available = False
        self.async_write_ha_state()


class AtmeexOnlineBinarySensor(CoordinatorEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, device: Device, coordinator: AtmeexDataCoordinator):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.device = device
        self.coordinator = coordinator
        device_mac = getattr(device.model, "mac", None)
        device_id = str(getattr(device.model, "id", "unknown"))
        self._attr_unique_id = f"{device_mac or device_id}_binary_online"
        self._attr_name = "В сети"
        self._attr_device_info = device_info_for(device)

    @property
    def is_on(self) -> bool | None:
        val = getattr(self.device.model, "online", None)
        return None if val is None else bool(val)

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same:
            self.device = same[0]
            self._attr_available = True
        else:
            self._attr_available = False
        self.async_write_ha_state()
