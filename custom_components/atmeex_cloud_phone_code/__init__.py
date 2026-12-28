import asyncio
from datetime import timedelta
import json
import logging
from pathlib import Path

import httpx
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .vendor.atmeexpy.atmeexpy.client import AtmeexClient

from .const import CONF_ACCESS_TOKEN, CONF_REFRESH_TOKEN, DOMAIN, PLATFORMS
from .const import CONF_AUTH_TYPE, AUTH_TYPE_BASIC, AUTH_TYPE_SMS, CONF_PHONE, CONF_CODE

_LOGGER = logging.getLogger(__name__)

FRONTEND_STATIC_URL = f"/{DOMAIN}/atmeex-breezer-card.js"
FRONTEND_FILE = Path(__file__).parent / "frontend" / "atmeex-breezer-card.js"
FRONTEND_FLAG = "_frontend_registered"


def _read_manifest_version() -> str:
    """Read integration version from manifest.json (run in executor)."""
    manifest_path = Path(__file__).parent / "manifest.json"
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return str(data.get("version") or "0")
    except Exception:
        return "0"


def device_info_for(device) -> dict:
    """Build shared HA device_info dict with firmware_version fallback."""
    model = device.model
    cond = getattr(model, "condition", None)
    device_mac = getattr(model, "mac", None)
    device_id = str(getattr(model, "id", "unknown"))
    identifier_value = device_mac or f"id-{device_id}"
    sw_ver = getattr(model, "fw_ver", None) or (
        getattr(cond, "firmware_version", None) if cond is not None else None
    )
    return {
        "identifiers": {(DOMAIN, identifier_value)},
        "manufacturer": "Atmeex",
        "model": getattr(model, "model", None),
        "name": getattr(model, "name", None) or "Бризер",
        "sw_version": sw_ver,
    }


async def async_setup(hass: HomeAssistant, config: dict):
    hass.data.setdefault(DOMAIN, {})

    if not hass.data[DOMAIN].get(FRONTEND_FLAG):
        if await hass.async_add_executor_job(FRONTEND_FILE.is_file):
            await hass.http.async_register_static_paths(
                [StaticPathConfig(FRONTEND_STATIC_URL, str(FRONTEND_FILE), cache_headers=True)]
            )
            version = await hass.async_add_executor_job(_read_manifest_version)
            add_extra_js_url(hass, f"{FRONTEND_STATIC_URL}?v={version}")
            hass.data[DOMAIN][FRONTEND_FLAG] = True
            _LOGGER.debug("Registered frontend card at %s?v=%s", FRONTEND_STATIC_URL, version)
        else:
            _LOGGER.warning("Frontend card file not found: %s", FRONTEND_FILE)

    SERVICE_FLAG = "_service_registered"
    if not hass.data[DOMAIN].get(SERVICE_FLAG):
        async def _async_service_reload(call):
            entry_id = call.data.get("entry_id")
            if not entry_id and hass.data.get(DOMAIN):
                ids = [
                    eid
                    for eid in hass.data[DOMAIN].keys()
                    if isinstance(eid, str) and not eid.startswith("_")
                ]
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
        api = AtmeexClient(refresh_token=refresh_token)
    elif auth_type == AUTH_TYPE_SMS:
        api = AtmeexClient(entry.data[CONF_PHONE], entry.data.get(CONF_CODE, ""))
        api.restore_tokens(entry.data.get(CONF_ACCESS_TOKEN), entry.data.get(CONF_REFRESH_TOKEN))
    else:
        api = AtmeexClient(entry.data[CONF_EMAIL], entry.data.get(CONF_PASSWORD))
        api.restore_tokens(entry.data.get(CONF_ACCESS_TOKEN), entry.data.get(CONF_REFRESH_TOKEN))

    coordinator = AtmeexDataCoordinator(hass, api, entry)
    hass.data[DOMAIN][entry.entry_id] = coordinator
    await coordinator.async_config_entry_first_refresh()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload config entry."""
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
        # Запоминаем последнюю активную позицию заслонки (0, 1 или 2) при включённом питании
        self.last_active_damp: dict[str, int] = dict(entry.options.get("last_active_damp", {}))
        self._pending_refresh_task: asyncio.Task | None = None

    def get_last_active_damp(self, device_id: str) -> int:
        val = self.last_active_damp.get(str(device_id), 0)
        return val if val in (0, 1, 2) else 0

    def schedule_refresh_after_command(self, delay: float = 7.0) -> None:
        """Immediately push optimistic state to HA entities and confirm from cloud after delay."""
        # Update remembered active damper immediately so rapid toggling works consistently
        for device in self.devices:
            settings = getattr(device.model, "settings", None)
            if settings is not None and getattr(settings, "u_pwr_on", False):
                damp = getattr(settings, "u_damp_pos", None)
                if damp in (0, 1, 2):
                    self.last_active_damp[str(getattr(device.model, "id", "unknown"))] = damp
        self.async_update_listeners()
        if self._pending_refresh_task and not self._pending_refresh_task.done():
            self._pending_refresh_task.cancel()

        async def _delayed():
            try:
                await asyncio.sleep(delay)
                await self.async_request_refresh()
            except asyncio.CancelledError:
                pass

        self._pending_refresh_task = self.hass.async_create_task(_delayed())

    async def _async_update_data(self):
        try:
            self.devices = await self.api.get_devices()
        except ValueError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except httpx.HTTPStatusError as err:
            if err.response is not None and err.response.status_code in (401, 403):
                raise ConfigEntryAuthFailed(
                    f"Authentication failed ({err.response.status_code})"
                ) from err
            raise UpdateFailed(f"HTTP error: {err}") from err
        except httpx.HTTPError as err:
            raise UpdateFailed(f"Communication error: {err}") from err

        current_access = self.entry.data.get(CONF_ACCESS_TOKEN)
        current_refresh = self.entry.data.get(CONF_REFRESH_TOKEN)
        new_access = self.api.auth._access_token
        new_refresh = self.api.auth._refresh_token

        if current_access != new_access or current_refresh != new_refresh:
            data = {**self.entry.data}
            data[CONF_ACCESS_TOKEN] = new_access
            data[CONF_REFRESH_TOKEN] = new_refresh
            self.hass.config_entries.async_update_entry(self.entry, data=data)

        changed = False
        for device in self.devices:
            settings = getattr(device.model, "settings", None)
            if settings is None:
                continue
            if getattr(settings, "u_pwr_on", False):
                damp = getattr(settings, "u_damp_pos", None)
                if damp in (0, 1, 2):
                    key = str(getattr(device.model, "id", "unknown"))
                    if self.last_active_damp.get(key) != damp:
                        self.last_active_damp[key] = damp
                        changed = True
        if changed:
            new_options = {**self.entry.options, "last_active_damp": self.last_active_damp}
            self.hass.config_entries.async_update_entry(self.entry, options=new_options)
