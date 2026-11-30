/*
  Contoh pengiriman batch ke server online.
  Gabungkan fungsi buffer + sendBatch() ini ke sketch ECG utama.
  Jangan mengganti pin/OLED/buzzer yang sudah berfungsi.
  Isi SERVER_URL, DEVICE_API_KEY, dan ACTIVE_EXAM_ID sesuai deployment.
*/
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>

const char* WIFI_SSID = "NAMA_WIFI";
const char* WIFI_PASSWORD = "PASSWORD_WIFI";
const char* SERVER_URL = "https://NAMA-APP.onrender.com/api/ecg/batch";
const char* DEVICE_API_KEY = "ISI_DEVICE_API_KEY";
const int ACTIVE_EXAM_ID = 1;

struct SampleItem { uint32_t t; int ecg; float bpm; bool hasBpm; };
SampleItem batch[25];
volatile int batchCount = 0;
portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;

// Panggil dari loop sampling utama setiap ada sampel baru.
// Fungsi ini hanya menyimpan data ke buffer; tidak melakukan koneksi internet.
void queueEcgSample(int ecgValue, float bpmValue, bool bpmValid) {
  portENTER_CRITICAL(&mux);
  if (batchCount < 25) {
    batch[batchCount++] = { millis(), ecgValue, bpmValue, bpmValid };
  }
  portEXIT_CRITICAL(&mux);
}

// Panggil kira-kira setiap 1 detik dari bagian komunikasi/network.
// Pastikan bukan dipanggil pada jalur timing sampling yang ketat.
void sendBatchToCloud() {
  if (WiFi.status() != WL_CONNECTED) return;
  SampleItem localCopy[25];
  int count = 0;
  portENTER_CRITICAL(&mux);
  count = batchCount;
  for (int i = 0; i < count; i++) localCopy[i] = batch[i];
  batchCount = 0;
  portEXIT_CRITICAL(&mux);
  if (count == 0) return;

  StaticJsonDocument<2500> doc;
  doc["exam_id"] = ACTIVE_EXAM_ID;
  JsonArray arr = doc.createNestedArray("samples");
  for (int i = 0; i < count; i++) {
    JsonObject s = arr.createNestedObject();
    s["t"] = localCopy[i].t;
    s["ecg"] = localCopy[i].ecg;
    if (localCopy[i].hasBpm) s["bpm"] = localCopy[i].bpm;
    else s["bpm"] = nullptr;
  }
  String body;
  serializeJson(doc, body);
  HTTPClient http;
  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_API_KEY);
  http.setTimeout(2500);
  int code = http.POST(body);
  http.end();
  // For production: if code fails, add retry queue instead of dropping samples.
}
