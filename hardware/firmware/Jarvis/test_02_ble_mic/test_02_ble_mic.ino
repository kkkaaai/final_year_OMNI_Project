/*
 * test_02_ble_mic.ino
 * Jarvis PCB — microphone streamed over BLE (mirror of firmware/WearableMic/
 * but with Jarvis pins and SPH0645 DC-removal capture).
 *
 * Arduino IDE settings: same as test_01_usb_mic (ESP32S3 Dev Module, USB CDC
 * On Boot = Enabled, OPI PSRAM, 16MB flash).
 *
 * Flow:
 *   1. Boot: init mic + BLE, advertise as "JarvisMic".
 *   2. A BLE central (scripts/ble_mic_check.py) connects and subscribes to
 *      the audio TX characteristic.
 *   3. Hold SW4 (IO13) -> sends "BUTTON_DOWN" marker, starts recording into
 *      PSRAM buffer, LED on. Release -> transmits the buffer in 480-byte
 *      notifications framed by "RECORDING_START" / "RECORDING_END" markers.
 */

#include <esp32-hal-psram.h>
#include "soc/soc.h"
#include "soc/rtc_cntl_reg.h"
#include "config.h"
#include "MicManager.h"
#include "BLEManager.h"

// Set to 1 to disable brownout detector — USE ONLY FOR DIAGNOSIS.
// If enabling this "fixes" startup, the real problem is your power supply.
#define DISABLE_BROWNOUT_DETECTOR 1

static const char* BLE_DEVICE_NAME = "JarvisMic";

// BLE notify pacing — stack drops packets if we push faster than the negotiated
// connection interval allows. 30ms is a safe default on macOS centrals.
static const size_t BLE_CHUNK_BYTES = 480;
static const uint32_t BLE_PACING_MS = 30;

MicManager micManager;
BLEManager bleManager;

bool isRecording = false;
unsigned long recordStartMs = 0;

bool          lastBtn        = false;
bool          stableBtn      = false;
unsigned long lastDebounceMs = 0;
const unsigned long DEBOUNCE_MS = 50;

int16_t* audio_buffer = nullptr;
size_t   audio_write  = 0;

void startRecording();
void stopRecording();
void captureAudio();
void sendBufferedAudio();

class AppCommandCallback : public CommandCallback {
public:
    void onCommandReceived(const char* command) override {
        String cmd = String(command);
        if (cmd.startsWith("CMD_START")) {
            if (!isRecording) startRecording();
        } else if (cmd == "CMD_STOP") {
            if (isRecording) stopRecording();
        } else if (cmd == "CMD_STATUS") {
            Serial.printf("Status: recording=%d, samples=%d\n",
                          isRecording, (int)audio_write);
        }
    }
};

AppCommandCallback commandCallback;

void setup() {
#if DISABLE_BROWNOUT_DETECTOR
    WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0);
#endif
    Serial.begin(115200);
    delay(1500);

    Serial.println();
    Serial.println("================================");
    Serial.println("Jarvis BLE mic test");
    Serial.println("================================");

    pinMode(BUTTON_PIN, INPUT_PULLUP);
    pinMode(LED_PIN, OUTPUT);
    digitalWrite(LED_PIN, LOW);

    size_t bufBytes = MAX_SAMPLES * sizeof(int16_t);
    if (psramFound()) {
        audio_buffer = (int16_t*)ps_malloc(bufBytes);
        Serial.printf("PSRAM buffer: %d bytes\n", (int)bufBytes);
    } else {
        audio_buffer = (int16_t*)malloc(bufBytes);
        Serial.printf("Internal RAM buffer: %d bytes\n", (int)bufBytes);
    }
    if (!audio_buffer) {
        Serial.println("ERR buffer alloc failed — halting");
        while (true) delay(1000);
    }
    memset(audio_buffer, 0, bufBytes);

    if (!micManager.begin()) {
        Serial.println("ERR mic init — halting");
        while (true) delay(1000);
    }

    bleManager.setCommandCallback(&commandCallback);
    if (!bleManager.begin(BLE_DEVICE_NAME)) {
        Serial.println("ERR BLE init — halting");
        while (true) delay(1000);
    }

    Serial.printf("READY sr=%d max_s=%d  name=%s\n",
                  SAMPLE_RATE, MAX_RECORD_SECONDS, BLE_DEVICE_NAME);
    Serial.println("Waiting for BLE central. Press SW4 to record.");
}

void loop() {
    bool pressed = (digitalRead(BUTTON_PIN) == LOW);

    if (pressed != lastBtn) lastDebounceMs = millis();
    lastBtn = pressed;

    if ((millis() - lastDebounceMs) > DEBOUNCE_MS && pressed != stableBtn) {
        stableBtn = pressed;
        if (stableBtn && !isRecording && bleManager.isConnected()) {
            startRecording();
        } else if (!stableBtn && isRecording) {
            stopRecording();
        }
    }

    if (isRecording) captureAudio();

    delay(5);
}

void startRecording() {
    Serial.println("Recording started");
    isRecording = true;
    recordStartMs = millis();
    audio_write = 0;
    digitalWrite(LED_PIN, HIGH);

    if (bleManager.isConnected()) {
        bleManager.sendNotification("BUTTON_DOWN");
    }
}

void captureAudio() {
    int16_t samples[CHUNK_SIZE];
    int n = micManager.readSamples(samples, CHUNK_SIZE);
    if (n <= 0) return;

    for (int i = 0; i < n && audio_write < MAX_SAMPLES; i++) {
        audio_buffer[audio_write++] = samples[i];
    }
    if (audio_write >= MAX_SAMPLES) {
        Serial.println("Max duration reached");
        stopRecording();
    }
}

void stopRecording() {
    isRecording = false;
    digitalWrite(LED_PIN, LOW);

    float duration = (millis() - recordStartMs) / 1000.0;
    Serial.printf("Recording stopped: %.1fs (%d samples)\n",
                  duration, (int)audio_write);

    if (bleManager.isConnected() && audio_write > 0) {
        sendBufferedAudio();
    }
}

void sendBufferedAudio() {
    size_t totalBytes = audio_write * sizeof(int16_t);
    uint8_t* ptr = (uint8_t*)audio_buffer;

    Serial.printf("Sending %d bytes over BLE...\n", (int)totalBytes);

    bleManager.sendNotification("RECORDING_START");
    delay(100);

    size_t bytesSent = 0;
    int packetCount = 0;
    unsigned long startMs = millis();

    for (size_t offset = 0; offset < totalBytes; offset += BLE_CHUNK_BYTES) {
        size_t len = BLE_CHUNK_BYTES;
        if (offset + len > totalBytes) len = totalBytes - offset;

        bleManager.sendAudioData(ptr + offset, len);
        bytesSent += len;
        packetCount++;
        delay(BLE_PACING_MS);
    }

    delay(100);
    bleManager.sendNotification("RECORDING_END");
    delay(200);

    unsigned long elapsed = millis() - startMs;
    Serial.printf("BLE transfer complete: %d packets, %d bytes in %lums\n",
                  packetCount, (int)bytesSent, elapsed);
}
