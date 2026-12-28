import logging
import traceback
import httpx
from dacite import from_dict

from .models import DeviceModel, DeviceSettingsSetModel

_LOGGER = logging.getLogger(__name__)


class Device:
    model: DeviceModel
    _http_client: httpx.AsyncClient

    def __init__(self, http_client: httpx.Client, data: dict):
        self._http_client = http_client
        self.model = from_dict(data_class=DeviceModel, data=data)

    async def _set_params(self, params: DeviceSettingsSetModel):
        payload = params.dict()
        resp = await self._http_client.put(
            f"/devices/{self.model.id}/params", json=payload
        )
        if resp.status_code >= 400:
            _LOGGER.warning(
                "PUT /devices/%s/params failed HTTP %s payload=%s body=%r",
                self.model.id,
                resp.status_code,
                payload,
                resp.text[:500],
            )
        resp.raise_for_status()
        # Atmeex API returns the pre-command settings snapshot and applies changes
        # asynchronously on the breezer (~4-6s), so apply the sent payload optimistically
        # to self.model.settings while a delayed GET /devices confirms the real state.
        if self.model.settings is not None:
            for k, v in payload.items():
                if hasattr(self.model.settings, k):
                    setattr(self.model.settings, k, v)

    async def set_params(self, **kwargs):
        """Send an atomic PUT /devices/{id}/params update."""
        await self._set_params(DeviceSettingsSetModel(**kwargs))

    async def set_power_and_damp(self, power: bool, damp_pos: int):
        """Atomically set power state and damper position (0=open, 1=mixed, 2=closed)."""
        if damp_pos not in (0, 1, 2):
            raise ValueError(f"damp_pos must be 0, 1 or 2: {damp_pos}")
        await self._set_params(
            DeviceSettingsSetModel(u_pwr_on=bool(power), u_damp_pos=int(damp_pos))
        )

    async def set_heat_temp(self, temp: int):
        """Set target heater temperature in tenths of a degree (100..300, step 5)."""
        temp = int(temp)
        if temp < 100 or temp > 300:
            raise ValueError(
                f"set_heat_temp temp must be between 100 and 300 (got {temp}); "
                "Atmeex API rejects -1000 with HTTP 422"
            )
        if temp % 10 not in (0, 5):
            raise ValueError(f"set_heat_temp temp ends not with 0 or 5: {temp}")

        await self._set_params(DeviceSettingsSetModel(u_temp_room=temp))

    async def set_fan_speed(self, fan_speed: int):
        fan_speed = int(fan_speed)
        if fan_speed < 0 or fan_speed > 6:
            raise ValueError(f"set_fan_speed fan_speed not between 0 and 6: {fan_speed}")

        await self._set_params(DeviceSettingsSetModel(u_fan_speed=fan_speed))

    async def set_humidifier(self, level: int):
        """Set humidifier level (0..3)."""
        level = int(level)
        if level < 0 or level > 3:
            raise ValueError(f"set_humidifier level must be between 0 and 3: {level}")

        await self._set_params(DeviceSettingsSetModel(u_hum_stg=level))

    async def set_power(self, power: bool):
        if power:
            await self.set_power_and_damp(True, 0)
        else:
            await self.set_power_and_damp(False, 2)

    async def enable_passive_ventilation(self):
        # Приточный клапан: питание выкл, заслонка открыта
        await self.set_power_and_damp(False, 0)

    async def enable_recuperation(self):
        # Смешанный режим: питание вкл, заслонка 1
        await self.set_power_and_damp(True, 1)

    async def open_supply_valve(self):
        # Приточный клапан: питание выкл, заслонка открыта
        await self.set_power_and_damp(False, 0)

    async def close_supply_valve(self):
        # Закрыть клапан и выключить
        await self.set_power_and_damp(False, 2)

    async def enable_supply_mode(self):
        # Приточная вентиляция: питание вкл, заслонка открыта
        await self.set_power_and_damp(True, 0)

    async def enable_recirculation(self):
        # Рециркуляция: питание вкл, заслонка закрыта
        await self.set_power_and_damp(True, 2)
