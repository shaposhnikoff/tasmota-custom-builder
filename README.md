# Tasmota Custom Builder

Соберите свою прошивку [Tasmota](https://github.com/arendst/Tasmota) в браузере
и запишите её на устройство через USB — без установки тулчейна.

## Как пользоваться

1. Откройте [страницу конструктора](https://shaposhnikoff.github.io/tasmota-custom-builder/).
2. Выберите чип (ESP32 или ESP8266) и опции (`MQTT через TLS`, `Berry`).
3. Вставьте персональный токен GitHub с правом `workflow` (он остаётся только в вашем браузере).
4. Нажмите **Собрать** — прошивка соберётся в GitHub Actions, `.bin` скачается на страницу.
5. Подключите устройство и нажмите **Подключить и прошить**.

## Как это устроено

- `.github/workflows/build.yml` — по `workflow_dispatch` клонирует Tasmota (закреплённая версия `v16.1.0`), генерирует `tasmota/user_config_override.h` из выбранных опций, собирает через PlatformIO и публикует `.bin` в release с детерминированным тегом `build-<чип>-<tls|plain>-<berry|nob>`.
- `.github/workflows/pages.yml` — собирает и публикует саму страницу на GitHub Pages.
- `web/` — страница: триггер сборки через GitHub API, скачивание `.bin` с release и прошивка через WebSerial (`esptool-js`).

## Сборка вручную

```sh
cd web && npm ci && npm run build   # бандл страницы в dist/web
```
