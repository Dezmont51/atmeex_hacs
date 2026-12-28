from dataclasses import dataclass, asdict
from typing import Optional

from dacite import from_dict

# u_pwr_on - питание вентилятора
# 
# u_damp_pos:
# 0 - открыта заслонка
# 1 - смешанный режим
# 2 - закрыта заслонка
# например можно послать {"u_pwr_on": false, "u_damp_pos": 0}
# и будет режим пассивного проветривания
# 
# u_temp_room - установка нагрева - температура * 10
# температура от 10 до 30 с шагом 0.5
# установка температуры -1000 выключает обогрев
# 
# u_fan_speed - скорость вентилятора - от 0 до 6

class Model:
    dict = asdict

@dataclass
class DeviceSettingsModel(Model):
    id: Optional[int] = None
    device_id: Optional[int] = None
    u_pwr_on: Optional[bool] = False
    u_fan_speed: Optional[int] = 0
    u_damp_pos: Optional[int] = 2
    u_hum_stg: Optional[int] = 0
    u_temp_room: Optional[int] = -1000
    u_auto: Optional[bool] = False
    u_night: Optional[bool] = False
    u_cool_mode: Optional[bool] = False
    u_night_start: Optional[str] = None
    u_night_stop: Optional[str] = None
    u_time_zone: Optional[str] = None

    @staticmethod
    def fromdict(data):
        return from_dict(data_class=DeviceSettingsModel, data=data)

@dataclass
class DeviceSettingsSetModel(Model):
    u_pwr_on: Optional[bool] = None
    u_fan_speed: Optional[int] = None
    u_damp_pos: Optional[int] = None
    u_temp_room: Optional[int] = None
    u_hum_stg: Optional[int] = None

    def dict(self):
        d = asdict(self, dict_factory=lambda x:
                   {k: v for (k, v) in x if v is not None})
        if len(d) == 0:
            raise ValueError("Can't serialize DeviceSettingsSet when every field is None")

        return d

@dataclass
class DeviceConditionModel(Model):
    time: Optional[str] = None
    pwr_on: Optional[bool | int] = None
    no_water: Optional[bool | int] = None
    co2_ppm: Optional[int] = None
    temp_in: Optional[int] = None
    temp_room: Optional[int] = None
    fan_speed: Optional[int] = None
    damp_pos: Optional[int] = None
    hum_room: Optional[int] = None
    hum_stg: Optional[int] = None
    firmware_version: Optional[str] = None
    server_time: Optional[str] = None
    device_id: Optional[int] = None
    created_at: Optional[str] = None

    @staticmethod
    def fromdict(data):
        return from_dict(data_class=DeviceConditionModel, data=data)

@dataclass
class DeviceModel(Model):
    id: int
    mac: Optional[str] = None
    type: Optional[int] = None
    name: Optional[str] = None
    room_id: Optional[int] = None
    owner_id: Optional[int] = None
    created_at: Optional[str] = None
    socket_id: Optional[str] = None
    fw_ver: Optional[str] = None
    model: Optional[str] = None
    online: Optional[bool] = None
    settings: Optional[DeviceSettingsModel] = None
    condition: Optional[DeviceConditionModel] = None

    @staticmethod
    def fromdict(data):
        return from_dict(data_class=DeviceModel, data=data)