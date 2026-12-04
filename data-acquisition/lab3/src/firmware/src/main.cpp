// DA3 valve bench firmware (Lab 3, part 1): relay-driven 3/2 valve, pulse length
// timed by an ESP32 hardware timer, pressure ADC stream at 100 Hz.
// Not yet here: UV LED, comparator interrupt, alarm latch (later steps of Lab 3).
//
// Safe state = relay pin LOW = relay coil off = valve without current
// (per assignment: syringe on air, disconnected from the pump). Verify on the bench.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <M5Unified.h>
#include <esp_log.h>
#include <esp_timer.h>
#include <soc/gpio_reg.h>

#ifndef RELAY_PIN
#define RELAY_PIN 2  // Grove yellow wire = G2 on AtomS3/AtomS3R; U023 DIN is the yellow wire
// (docs.m5stack.com/en/unit/relay, /en/core/AtomS3, /en/core/AtomS3R). HIGH = coil on = COM-NO closed.
#endif

namespace {
constexpr int kRelayPin = RELAY_PIN;
constexpr int kAdcPin = 5;              // same sensor input as Lab 2
constexpr uint32_t kPeriodMs = 10;      // 100 Hz, as in Lab 1/2
constexpr uint32_t kMinPulseMs = 1;
constexpr uint32_t kMaxPulseMs = 2000;  // bench limit; long pulses are refused
constexpr uint32_t kUsbLostMs = 100;    // Lab 2: the USB flag can flicker shortly
static_assert(kRelayPin < 32, "ISR writes GPIO_OUT_W1TC_REG (pins 0..31)");

hw_timer_t* pulseTimer = nullptr;
volatile bool pulseActive = false;
volatile bool pulseEnded = false;
volatile int64_t pulseStartUs = 0, pulseEndUs = 0;
uint32_t pulseId = 0, pulseMs = 0;

bool streaming = false;
uint32_t nextSample = 0, seq = 0, missed = 0, displayAt = 0;
uint32_t usbDownSince = 0;
bool usbDown = false;
char line[128]{};
size_t used = 0;
uint32_t lineStarted = 0;

inline void IRAM_ATTR relayOff() { REG_WRITE(GPIO_OUT_W1TC_REG, 1UL << kRelayPin); }
inline void relayOn() { REG_WRITE(GPIO_OUT_W1TS_REG, 1UL << kRelayPin); }

// Hardware timer alarm: closes the valve itself, whatever the main loop is doing.
void IRAM_ATTR onPulseEnd() {
  relayOff();
  pulseEndUs = esp_timer_get_time();
  pulseActive = false;
  pulseEnded = true;
}

void forceSafe() {
  timerStop(pulseTimer);
  timerAlarmDisable(pulseTimer);
  relayOff();
  pulseActive = false;
}

void reply(const char* ev, const char* why = nullptr) {
  JsonDocument d;
  d["ev"] = ev;
  d["t"] = millis();
  if (why) d["why"] = why;
  serializeJson(d, Serial);
  Serial.println();
}

void screen() {
  M5.Display.fillScreen(TFT_BLACK);
  M5.Display.setCursor(2, 2);
  M5.Display.setTextColor(TFT_WHITE, TFT_BLACK);
  M5.Display.println("DA3 VALVE V1");
  M5.Display.printf("relay G%d\nadc G%d\n", kRelayPin, kAdcPin);
}

void dispense(uint32_t ms) {
  pulseId++;
  pulseMs = ms;
  pulseEnded = false;
  // One-shot re-arm from task context: stop, reset, alarm, enable, start (arduino-esp32 #7202,
  // forum.arduino.cc/t/1113582). The ISR itself never calls timer APIs.
  timerStop(pulseTimer);
  timerAlarmDisable(pulseTimer);
  timerWrite(pulseTimer, 0);
  timerAlarmWrite(pulseTimer, static_cast<uint64_t>(ms) * 1000ULL, false);  // 1 tick = 1 us
  pulseActive = true;
  timerAlarmEnable(pulseTimer);
  timerStart(pulseTimer);  // timer armed before the output goes on
  pulseStartUs = esp_timer_get_time();
  relayOn();
  JsonDocument d;
  d["ev"] = "dispense_start";
  d["t"] = millis();
  d["n"] = pulseId;
  d["ms"] = ms;
  serializeJson(d, Serial);
  Serial.println();
}

void command() {
  JsonDocument doc;
  if (deserializeJson(doc, line) != DeserializationError::Ok || !doc.is<JsonObject>()) {
    reply("rejected", "bad_json");
    return;
  }
  const char* cmd = doc["cmd"] | "";
  if (!strcmp(cmd, "dispense")) {
    if (!doc["ms"].is<uint32_t>()) { reply("rejected", "ms_missing"); return; }
    const uint32_t ms = doc["ms"].as<uint32_t>();
    if (ms < kMinPulseMs || ms > kMaxPulseMs) { reply("rejected", "ms_range"); return; }
    if (pulseActive) { reply("rejected", "busy"); return; }
    dispense(ms);
  } else if (!strcmp(cmd, "stop")) {
    forceSafe();
    reply("stopped");
  } else if (!strcmp(cmd, "stream")) {
    streaming = doc["on"] | false;
    seq = 0; missed = 0; nextSample = millis();
    reply(streaming ? "stream_on" : "stream_off");
  } else if (!strcmp(cmd, "clear")) {
    reply("cleared");  // alarm latch comes with the comparator step
  } else if (!strcmp(cmd, "uv")) {
    reply("rejected", "uv_not_in_this_firmware");
  } else {
    reply("rejected", "unknown_cmd");
  }
}
}  // namespace

void setup() {
  pinMode(kRelayPin, OUTPUT);
  digitalWrite(kRelayPin, LOW);  // safe state first, before anything else
  esp_log_level_set("*", ESP_LOG_NONE);
  auto cfg = M5.config();
  M5.begin(cfg);
  M5.Display.setRotation(0);
  M5.Display.setBrightness(128);
  Serial.begin(115200);
  Serial.setTxTimeoutMs(50);
  pinMode(kAdcPin, INPUT);
  analogReadResolution(12);
  analogSetPinAttenuation(kAdcPin, ADC_11db);
  pulseTimer = timerBegin(0, 80, true);  // 80 MHz / 80 = 1 MHz
  timerStop(pulseTimer);  // avoid the spurious first alarm (arduino-esp32 #7202)
  timerAttachInterrupt(pulseTimer, &onPulseEnd, true);
  screen();
  JsonDocument d;
  d["ev"] = "ready";
  d["fw"] = "DA3_VALVE_V1";
  d["relay_pin"] = kRelayPin;
  d["grove_pin1"] = M5.getPin(m5::pin_name_t::port_a_pin1);
  d["adc_pin"] = kAdcPin;
  d["max_ms"] = kMaxPulseMs;
  serializeJson(d, Serial);
  Serial.println();
}

void loop() {
  M5.update();
  if (M5.BtnA.wasPressed()) { forceSafe(); reply("stopped", "button"); }

  // USB gone for real -> valve to safe state (the timer would end it anyway).
  if (!Serial) {
    if (!usbDown) { usbDown = true; usbDownSince = millis(); }
    if (millis() - usbDownSince >= kUsbLostMs && pulseActive) forceSafe();
  } else {
    usbDown = false;
  }

  if (used && millis() - lineStarted > 1000) { used = 0; reply("rejected", "partial_line"); }
  for (int budget = 0; budget < 128 && Serial.available(); ++budget) {
    const int c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (used) { line[used] = 0; command(); used = 0; }
    } else if (c < 32 || c > 126 || used >= sizeof(line) - 1) {
      used = 0; reply("rejected", "framing");
      break;
    } else {
      if (!used) lineStarted = millis();
      line[used++] = static_cast<char>(c);
    }
  }

  if (pulseEnded) {
    pulseEnded = false;
    JsonDocument d;
    d["ev"] = "dispense_end";
    d["t"] = millis();
    d["n"] = pulseId;
    d["ms"] = pulseMs;
    d["fw_us"] = static_cast<long>(pulseEndUs - pulseStartUs);  // Atom's own count; scope is the reference
    serializeJson(d, Serial);
    Serial.println();
  }

  const uint32_t now = millis();
  if (streaming && static_cast<int32_t>(now - nextSample) >= 0) {
    const uint32_t skipped = (now - nextSample) / kPeriodMs;
    missed += skipped;
    nextSample += (skipped + 1) * kPeriodMs;
    uint32_t sum = 0;
    for (int i = 0; i < 8; ++i) sum += analogRead(kAdcPin);
    char p[112];
    const int n = snprintf(p, sizeof(p), "{\"t\":%lu,\"adc\":%lu,\"valve\":%d,\"seq\":%lu,\"missed\":%lu}\n",
                           (unsigned long)now, (unsigned long)(sum / 8), pulseActive ? 1 : 0,
                           (unsigned long)seq++, (unsigned long)missed);
    if (n > 0 && n < (int)sizeof(p)) Serial.write(reinterpret_cast<const uint8_t*>(p), n);
  }

  if (static_cast<int32_t>(now - displayAt) >= 0) {
    displayAt = now + 250;
    M5.Display.fillRect(0, 40, 128, 40, pulseActive ? TFT_DARKGREEN : TFT_BLACK);
    M5.Display.setCursor(2, 44);
    M5.Display.printf("VALVE %s\n#%lu %lu ms\n", pulseActive ? "OPEN" : "off",
                      (unsigned long)pulseId, (unsigned long)pulseMs);
  }
  delay(1);
}
