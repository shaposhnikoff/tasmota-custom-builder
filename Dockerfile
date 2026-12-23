FROM python:3.12-slim

# git is needed by PlatformIO's dependency manager.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir platformio==6.1.18

# Warm up ~/.platformio with the ESP32 and ESP8266 toolchains + frameworks that
# Tasmota v16.1.0 uses. The actual compile result is discarded; only the
# downloaded packages (in /root/.platformio) are kept in the image.
RUN git clone --depth 1 --branch v16.1.0 https://github.com/arendst/Tasmota.git /tmp/tasmota \
    && cd /tmp/tasmota \
    && (pio run -e tasmota32 || true) \
    && (pio run -e tasmota || true) \
    && rm -rf /tmp/tasmota

WORKDIR /project
