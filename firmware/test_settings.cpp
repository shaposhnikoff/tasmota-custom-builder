// Exercise the exact serial receiver with an in-memory settings pool.
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>

constexpr int INPUT_BUFFER_SIZE = 800;
enum { SET_STASSID1, SET_STAPWD1, SET_MQTT_HOST, SET_MQTT_USER, SET_MQTT_PWD };
struct {
  char text_pool[5][129];
  int sta_active, mqtt_port;
  struct { bool mqtt_enabled; } flag;
  struct { bool mqtt_tls; } flag4;
} storage{};
auto *Settings = &storage;
struct { int restart_flag; } TasmotaGlobal;
struct {
  std::string response;
  void println(const char *line) { response = line; }
} TasConsole;

int fail_at = -1;
const char *SettingsText(int i) { return storage.text_pool[i]; }
bool SettingsUpdateText(int index, const char *s) {
  if (index == fail_at) { return false; }
  assert(strlen(s) < sizeof(storage.text_pool[index]));
  strcpy(storage.text_pool[index], s);
  return true;
}

#include "serial_settings.h"

static std::string send(const char *data) {
  char buffer[INPUT_BUFFER_SIZE]{};
  assert(strlen(data) < sizeof(buffer));
  strcpy(buffer, data);
  BuilderSerial(buffer);
  for (auto byte : buffer) { assert(byte == 0); }
  return TasConsole.response;
}

int main() {
#ifdef ESP32
  assert(send("TCB1?") == "TCB1 READY ESP32");
#else
  assert(send("TCB1?") == "TCB1 READY ESP8266");
#endif
  assert(send("TCB1!zz,,,,,8883,1") == "TCB1 ERROR");
  assert(send("TCB1!61,6263,,,,1883,0") == "TCB1 ERROR");
  assert(send("TCB1!,,610a6272,,,1883,0") == "TCB1 ERROR");
  assert(send("TCB1!,,61,,,65536,1") == "TCB1 ERROR");
  assert(!TasmotaGlobal.restart_flag);
  assert(send("TCB1!61,3132333435363738,,,,1883,0") == "TCB1 OK");
  assert(!strcmp(SettingsText(SET_STASSID1), "a"));
  assert(!storage.flag.mqtt_enabled);
  TasmotaGlobal.restart_flag = 0;
  fail_at = SET_MQTT_PWD;
  assert(send("TCB1!,,6162,6364,6566,1883,0") == "TCB1 ERROR");
  assert(!*SettingsText(SET_MQTT_HOST) && !TasmotaGlobal.restart_flag);
  fail_at = -1;
#ifdef USE_MQTT_TLS
  assert(send("TCB1!,,6162,6364,653b66,8883,1") == "TCB1 OK");
  assert(!strcmp(SettingsText(SET_MQTT_PWD), "e;f"));
  assert(storage.flag4.mqtt_tls && storage.flag.mqtt_enabled && storage.mqtt_port == 8883);
  assert(!strcmp(SettingsText(SET_STASSID1), "a"));
  assert(TasmotaGlobal.restart_flag == 2);
#else
  assert(send("TCB1!,,6162,6364,653b66,8883,1") == "TCB1 ERROR");
#endif
}
