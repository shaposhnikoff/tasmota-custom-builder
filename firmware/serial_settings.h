#pragma once

// This protocol is handled only at the physical serial input, before command
// logging. Values are UTF-8 bytes in hex so no input can become a command.
#ifdef DEBUG_FUNC_SETTINGSUPDATETEXT
#error "Settings text tracing must remain off for serial provisioning"
#endif

static bool BuilderDecode(char *text, size_t limit) {
  const char *digits = "0123456789abcdef";
  size_t length = strlen(text);
  if (length % 2 || length > limit * 2) { return false; }
  for (size_t i = 0; i < length; i += 2) {
    const char *hi = strchr(digits, text[i]);
    const char *lo = strchr(digits, text[i + 1]);
    if (!hi || !lo) { return false; }
    unsigned value = (hi - digits) * 16 + (lo - digits);
    if (value < 32 || value == 127) { return false; }
    text[i / 2] = static_cast<char>(value);
  }
  text[length / 2] = 0;
  return true;
}

static bool BuilderSave(char *data) {
  // Five encoded strings, a decimal port, then the TLS toggle.
  char *fields[7] = {data};
  for (size_t i = 1; i < 7; ++i) {
    char *separator = strchr(fields[i - 1], ',');
    if (!separator) { return false; }
    *separator = 0;
    fields[i] = separator + 1;
  }
  const uint32_t indexes[] = {SET_STASSID1, SET_STAPWD1, SET_MQTT_HOST, SET_MQTT_USER, SET_MQTT_PWD};
  const size_t limits[] = {32, 63, 128, 64, 64};
  for (size_t i = 0; i < 5; ++i) {
    if (!BuilderDecode(fields[i], limits[i])) { return false; }
  }
  bool wifi = fields[0][0];
  bool mqtt = fields[2][0];
  if (!wifi && !mqtt) { return false; }
  if (!wifi && fields[1][0]) { return false; }
  if (wifi && strlen(fields[1]) < 8) { return false; }
  if (!mqtt && (fields[3][0] || fields[4][0])) { return false; }
  char *end;
  long port = strtol(fields[5], &end, 10);
  if (*end || port < 2 || port > 65535) { return false; }
  if (strcmp(fields[6], "0") && strcmp(fields[6], "1")) { return false; }
  bool tls = fields[6][0] == '1';
#ifndef USE_MQTT_TLS
  if (mqtt && tls) { return false; }
#endif

  // Restore all text fields together if the settings pool is full.
  const size_t size = sizeof(Settings->text_pool);
  void *saved = malloc(size);
  if (!saved) { return false; }
  memcpy(saved, Settings->text_pool, size);
  bool ok = true;
  for (size_t i = wifi ? 0 : 2; i < (mqtt ? 5 : 2); ++i) {
    if (!SettingsUpdateText(indexes[i], fields[i]) || strcmp(SettingsText(indexes[i]), fields[i])) {
      memcpy(Settings->text_pool, saved, size);
      ok = false;
      break;
    }
  }
  memset(saved, 0, size);
  free(saved);
  if (!ok) { return false; }
  if (wifi) { Settings->sta_active = 0; }
  if (mqtt) {
    Settings->mqtt_port = port;
    Settings->flag.mqtt_enabled = true;
    Settings->flag4.mqtt_tls = tls;
  }
  TasmotaGlobal.restart_flag = 2;
  return true;
}

static void BuilderSerial(char *line) {
  if (!strcmp(line, "TCB1?")) {
#ifdef ESP32
    TasConsole.println("TCB1 READY ESP32");
#else
    TasConsole.println("TCB1 READY ESP8266");
#endif
  } else {
    bool ok = !strncmp(line, "TCB1!", 5) && BuilderSave(line + 5);
    TasConsole.println(ok ? "TCB1 OK" : "TCB1 ERROR");
  }
  memset(line, 0, INPUT_BUFFER_SIZE);
}
