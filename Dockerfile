FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv

# PlatformIO installs toolchains from Git and compressed archives.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git build-essential unzip xz-utils \
    && rm -rf /var/lib/apt/lists/*

RUN uv pip install --system --no-cache platformio==6.2.0 \
    && useradd --create-home --uid 1001 builder \
    && mkdir /project && chown builder:builder /project

# Match the GitHub-hosted runner's workspace owner and reuse its toolchain cache.
USER builder
WORKDIR /project

# Only publish an image if both pinned targets build usable firmware artifacts.
RUN git clone --depth 1 --branch v16.1.0 https://github.com/arendst/Tasmota.git /tmp/tasmota \
    && cd /tmp/tasmota \
    && touch tasmota/user_config_override.h \
    && pio run -e tasmota32 \
    && test -s build_output/firmware/tasmota32.bin \
    && test -s build_output/firmware/tasmota32.factory.bin \
    && pio run -e tasmota \
    && test -s build_output/firmware/tasmota.bin \
    && rm -rf /tmp/tasmota
