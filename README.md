# Atmeex Cloud + phone_code — интеграция для Home Assistant

Интеграция Home Assistant для управления бризерами Atmeex Airnanny через облачный API (`api.iot.atmeex.com`).

Возможности:
- авторизация по коду из СМС (`phone_code`) или по e-mail и паролю;
- повторная авторизация (`reauth`) и перенастройка (`reconfigure`) без удаления интеграции;
- совместимость с Home Assistant 2026 (`FanEntityFeature.SET_SPEED`, нативные температурные атрибуты `ClimateEntity`);
- локальные иконки и логотип интеграции в каталоге `brand/`;
- взаимоисключающие режимы работы с атомарным обновлением питания и заслонки;
- кастомная карточка Lovelace (`Atmeex Breezer Card`), встроенная в интеграцию и регистрируемая автоматически.

## Установка интеграции

### Вариант 1: через HACS / Home Assistant Marketplace (рекомендуется)

1. Убедитесь, что в Home Assistant установлен HACS (или встроенный **Marketplace** в HA 2026+).
2. Откройте HACS / Marketplace → меню `⋮` → **Пользовательские репозитории** (Custom repositories).
3. Добавьте:
   - URL: `https://github.com/Dezmont51/atmeex_hacs`
   - Тип (Category): `Integration`
4. Найдите **Atmeex cloud + phone_code** и нажмите **Установить** (Download).
5. Перезапустите Home Assistant.

### Вариант 2: вручную

1. Скопируйте каталог `custom_components/atmeex_cloud_phone_code` из этого репозитория в `<config>/custom_components/atmeex_cloud_phone_code` вашего Home Assistant.
2. Перезапустите Home Assistant.

## Настройка и подключение

1. Откройте **Настройки → Устройства и службы → Добавить интеграцию**.
2. Найдите и выберите **Atmeex cloud + phone_code**.
3. Выберите способ авторизации:
   - **По СМС** — введите номер телефона в формате `+7...`, затем введите код, пришедший в СМС.
   - **По паролю** — введите e-mail и пароль от аккаунта Atmeex.
4. Дождитесь создания устройства и сущностей.

### Повторный вход (если истекла сессия)

Удалять интеграцию не нужно:
- когда токен протухнет, Home Assistant сам покажет запрос **Повторный вход в Atmeex** (`reauth_confirm`);
- также можно в любой момент открыть карточку интеграции → меню `⋮` → **Перенастроить** (`reconfigure`) и заново пройти вход по СМС или паролю.

## Сущности и режимы работы

Интеграция создаёт сущности для управления бризером и чтения его состояния:
- **Режимы работы** (строго взаимоисключающие — одновременно активен только один):
  - **Приточная вентиляция** (`supply_mode`)
  - **Рециркуляция** (`recirculation`)
  - **Смешанный режим** (`mixed_mode`)
  - **Приточный клапан** (`supply_valve`)
  - **Выключен** (`off`)
- **Температура**: уставка в диапазоне `10–30 °C` (с защитой от выхода за пределы API `100…300`).
- **Скорость вентилятора** и **мощность увлажнителя** (`0..3`).
- **Датчики**: температура в комнате, температура притока, влажность.
- **Бинарные датчики**: статус в сети, индикация «Нет воды».

> Облачный API Atmeex применяет команды асинхронно (~4–6 с). Интеграция обновляет состояние оптимистично и выполняет отложенную сверку с сервером.

## Подключение кастомной карточки (`Atmeex Breezer Card`)

Начиная с версии **`v0.2.1`** карточка встроена внутрь интеграции (`custom_components/atmeex_cloud_phone_code/frontend/atmeex-breezer-card.js`) и регистрируется в Home Assistant **автоматически** через `add_extra_js_url`.

- Копировать файл в `www/` и вручную добавлять ресурс в Lovelace **не нужно**.
- При обновлении интеграции через HACS / Marketplace карточка обновляется вместе с ней, а кэш браузера сбрасывается автоматически по версии из `manifest.json` (`?v=<version>`).

После установки или обновления интеграции:

1. Перезапустите Home Assistant.
2. Сделайте жёсткое обновление страницы в браузере (`Ctrl+F5` / `Cmd+Shift+R`).
3. Перейдите в режим редактирования дашборда → **Добавить карточку** и выберите **Atmeex Breezer Card** из списка (либо добавьте через **Вручную** / Manual YAML).

> **Если ранее обновлялись с `v0.2.0` или ниже:** удалите старый ручной ресурс `/local/atmeex-breezer-card.js` в **Настройки → Панели → ⋮ → Ресурсы** и файл `<config>/www/atmeex-breezer-card.js`.

Минимальный конфиг (используются имена сущностей по умолчанию):

```yaml
type: custom:atmeex-breezer-card
title: Бризер
```

Полный конфиг (если у ваших сущностей другие ID):

```yaml
type: custom:atmeex-breezer-card
title: Бризер
temp_entity: number.brizer_temperatura
fan_speed_entity: number.brizer_skorost
humidifier_entity: number.brizer_moshchnost_uvlazhnitelia
power_entity: switch.brizer_vkl_vykl
mode_select_entity: select.brizer_rezhim_raboty
room_temp_entity: sensor.brizer_temperatura_v_komnate
in_temp_entity: sensor.brizer_temperatura_pritoka
humidity_entity: sensor.brizer_vlazhnost
no_water_entity: binary_sensor.brizer_net_vody
online_entity: binary_sensor.brizer_v_seti
modes:
  - key: supply_mode
    entity: switch.brizer_pritochnaia_ventiliatsiia
    label: Приточная вентиляция
    icon: mdi:arrow-right
  - key: recirculation
    entity: switch.brizer_retsirkuliatsiia
    label: Рециркуляция
    icon: mdi:autorenew
  - key: mixed_mode
    entity: switch.brizer_smeshannyi_rezhim
    label: Смешанный режим
    icon: mdi:sync
  - key: supply_valve
    entity: switch.brizer_pritochnyi_klapan
    label: Приточный клапан
    icon: mdi:weather-windy
```

## Отладка

- Журналы в UI: **Настройки → Система → Журналы**.
- Подробное логирование в `configuration.yaml`:

```yaml
logger:
  default: warning
  logs:
    custom_components.atmeex_cloud_phone_code: debug
```
