import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import EntityCategory

from . import AtmeexDataCoordinator
from .const import DOMAIN
from .vendor.atmeexpy.atmeexpy.device import Device

_LOGGER = logging.getLogger(__name__)


SWITCH_TYPES: tuple = ()  # кнопки режимов перенесены в switch-платформу


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    coordinator: AtmeexDataCoordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities: list[ButtonEntity] = []

    # Кнопка перезагрузки интеграции (одна на конфиг-энтри)
    entities.append(AtmeexReloadButton(coordinator))

    # Больше не создаём режимные кнопки: теперь это тумблеры (switch)

    async_add_entities(entities)


class AtmeexModeSwitch:  # заглушка для совместимости удалена
    pass

    def _handle_coordinator_update(self) -> None:
        device_id = self.device.model.id
        same_devices = [d for d in self.coordinator.devices if d.model.id == device_id]
        if same_devices:
            self.device = same_devices[0]
        self.async_write_ha_state()


class AtmeexReloadButton(CoordinatorEntity, ButtonEntity):
    """Кнопка перезагрузки интеграции: чистит сущности и перезагружает конфиг-энтри."""

    def __init__(self, coordinator: AtmeexDataCoordinator):
        CoordinatorEntity.__init__(self, coordinator=coordinator)
        self.coordinator = coordinator
        self._attr_name = "Перезагрузить интеграцию"
        self._attr_icon = "mdi:reload"
        self._attr_unique_id = f"{DOMAIN}_{self.coordinator.entry.entry_id}_reload"
        self._attr_entity_category = EntityCategory.CONFIG

        # Привяжем кнопку к первому устройству интеграции, чтобы она была видна в карточке устройства
        try:
            if self.coordinator.devices:
                d = self.coordinator.devices[0]
                device_mac = getattr(d.model, "mac", None)
                device_id = str(getattr(d.model, "id", "unknown"))
                identifier_value = device_mac or f"id-{device_id}"
                manufacturer = "Atmeex"
                model_name = getattr(d.model, "model", None)
                sw_ver = getattr(d.model, "fw_ver", None)
                device_name = getattr(d.model, "name", None)
                self._attr_device_info = {
                    "identifiers": {(DOMAIN, identifier_value)},
                    "manufacturer": manufacturer,
                    "model": model_name,
                    "name": device_name,
                    "sw_version": sw_ver,
                }
        except Exception:
            pass

    async def async_press(self) -> None:
        # Удаляем все сущности этой интеграции для текущего config_entry
        try:
            ent_reg = er.async_get(self.coordinator.hass)
            ent_entries = er.async_entries_for_config_entry(ent_reg, self.coordinator.entry.entry_id)
            for ent in ent_entries:
                ent_reg.async_remove(ent.entity_id)
        except Exception:
            _LOGGER.exception("Reload button: failed to cleanup entity registry before reload")

        # Перезагружаем конфиг-энтри (создаст актуальные сущности)
        await self.coordinator.hass.config_entries.async_reload(self.coordinator.entry.entry_id)

