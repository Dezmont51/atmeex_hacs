from datetime import timedelta
import logging

from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
)
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import device_registry as dr

from .vendor.atmeexpy.atmeexpy.client import AtmeexClient

from .const import CONF_ACCESS_TOKEN, CONF_REFRESH_TOKEN, DOMAIN, PLATFORMS
from .const import CONF_AUTH_TYPE, AUTH_TYPE_BASIC, AUTH_TYPE_SMS, CONF_PHONE, CONF_CODE

_LOGGER = logging.getLogger(__name__)

async def async_setup(hass: HomeAssistant, config: dict):
    hass.data.setdefault(DOMAIN, {})

    # Регистрация сервисa перезагрузки интеграции: atmeex_cloud_phone_code.reload
    SERVICE_FLAG = "_service_registered"
    if not hass.data[DOMAIN].get(SERVICE_FLAG):
        async def _async_service_reload(call):
            entry_id = call.data.get("entry_id")
            # Если entry_id не указан и у домена один entry — перезагрузим его
            if not entry_id:
                if hass.data.get(DOMAIN):
                    ids = [eid for eid in hass.data[DOMAIN].keys() if isinstance(eid, str)]
                    entry_id = ids[0] if ids else None
            if entry_id:
                await hass.services.async_call(
                    "homeassistant",
                    "reload_config_entry",
                    {"entry_id": entry_id},
                    blocking=True,
                )

        hass.services.async_register(DOMAIN, "reload", _async_service_reload)
        hass.data[DOMAIN][SERVICE_FLAG] = True

    return True

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry):
    auth_type = entry.data.get(CONF_AUTH_TYPE, AUTH_TYPE_BASIC)
    _LOGGER.debug("Init setup_entry auth_type=%s", auth_type)

    refresh_token = entry.data.get(CONF_REFRESH_TOKEN)
    if refresh_token:
        # Авторизация строго по refresh_token
        api = AtmeexClient(refresh_token=refresh_token)
    elif auth_type == AUTH_TYPE_SMS:
        api = AtmeexClient(entry.data[CONF_PHONE], entry.data.get(CONF_CODE, ""))
        api.restore_tokens(entry.data.get(CONF_ACCESS_TOKEN), entry.data.get(CONF_REFRESH_TOKEN))
    else:
        api = AtmeexClient(entry.data[CONF_EMAIL], entry.data[CONF_PASSWORD])
        api.restore_tokens(entry.data.get(CONF_ACCESS_TOKEN), entry.data.get(CONF_REFRESH_TOKEN))

    coordinator = AtmeexDataCoordinator(hass, api, entry)
    hass.data[DOMAIN][entry.entry_id] = coordinator
    await coordinator.async_refresh()

    # # Очистка устаревших сущностей из реестра (оставляем только climate)
    # try:
    #     ent_reg = er.async_get(hass)
    #     ent_entries = er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    #     removed_device_ids = set()
    #     for ent in ent_entries:
    #         # Сохраняем только наши новые climate-сущности (по unique_id префиксу)
    #         if ent.domain != "climate" or not (ent.unique_id or "").startswith(f"{DOMAIN}_climate_"):
    #             _LOGGER.debug("Removing stale entity from registry: %s (domain=%s)", ent.entity_id, ent.domain)
    #             if ent.device_id:
    #                 removed_device_ids.add(ent.device_id)
    #             ent_reg.async_remove(ent.entity_id)

    #     # Удаляем пустые устройства без сущностей
    #     try:
    #         dev_reg = dr.async_get(hass)
    #         for device_id in list(removed_device_ids):
    #             # Проверим, остались ли у устройства сущности
    #             still_has_entities = any(e.device_id == device_id for e in er.async_entries_for_device(ent_reg, device_id))
    #             if not still_has_entities:
    #                 _LOGGER.debug("Removing orphan device from registry: %s", device_id)
    #                 dev_reg.async_remove_device(device_id)
    #     except Exception as dev_exc:
    #         _LOGGER.debug("Device registry cleanup skipped: %s", dev_exc)
    # except Exception as exc:
    #     _LOGGER.debug("Failed to cleanup registries: %s", exc)

    # Forward entry to platforms (modern API)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Выгрузить конфиг-энтри (нужно для корректного reload)."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok

class AtmeexDataCoordinator(DataUpdateCoordinator):

    def __init__(self, hass: HomeAssistant, api: AtmeexClient, entry: ConfigEntry):
        super().__init__(
            hass,
            _LOGGER,
            name="Atmeex Coordinator",
            update_interval=timedelta(seconds=60),
        )

        self.hass = hass
        self.api = api
        self.devices = []
        self.entry: ConfigEntry = entry
        # Храним последнее ненулевое значение заслонки (u_damp_pos in {1,2}) по устройствам
        self.last_nonzero_damp: dict[str, int] = dict(entry.options.get("last_nonzero_damp", {}))

    async def _async_update_data(self):
        self.devices = await self.api.get_devices()

        current_access = self.entry.data.get(CONF_ACCESS_TOKEN)
        current_refresh = self.entry.data.get(CONF_REFRESH_TOKEN)
        new_access = self.api.auth._access_token
        new_refresh = self.api.auth._refresh_token

        if current_access != new_access or current_refresh != new_refresh:
            data = {**self.entry.data}
            data[CONF_ACCESS_TOKEN] = new_access
            data[CONF_REFRESH_TOKEN] = new_refresh
            self.hass.config_entries.async_update_entry(self.entry, data=data)

        # Обновим сохранённые последние ненулевые значения заслонки
        changed = False
        for device in self.devices:
            try:
                damp = (lambda v: 2 if v is None else int(v))(getattr(device.model.settings, "u_damp_pos", None))
                if damp != 2:
                    key = str(getattr(device.model, "id", "unknown"))
                    if self.last_nonzero_damp.get(key) != damp:
                        self.last_nonzero_damp[key] = damp
                        changed = True
            except Exception:
                continue
        if changed:
            new_options = {**self.entry.options, "last_nonzero_damp": self.last_nonzero_damp}
            self.hass.config_entries.async_update_entry(self.entry, options=new_options)
