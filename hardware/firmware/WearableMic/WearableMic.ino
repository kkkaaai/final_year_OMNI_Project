/*
 * WearableMic.ino - Main entry point
 * ESP32-S3 + INMP441 mic-only BLE streaming device
 *
 * Press button (GPIO 7) or send CMD_START over BLE to record.
 * Release button or send CMD_STOP to stop.
 * Audio streams as 8kHz 16-bit mono PCM over BLE NOTIFY.
 */

#include <esp32-hal-psram.h>
#include "config.h"
#include "MicManager.h"
#include "BLEManager.h"

// ========= Manager Instances =========
MicManager micManager;
BLEManager bleManager;

// ========= Application State =========
bool isRecording = false;
unsigned long recordStartTime = 0;

// ========= Button Debounce =========
bool lastButtonState = false;       // false = not pressed
bool stableButtonState = false;
unsigned long lastDebounceTime = 0;
const unsigned long DEBOUNCE_MS = 50;

// ========= Audio Buffer =========
int16_t* audio_buffer = nullptr;
size_t audio_write_index = 0;

// ========= Forward Declarations =========
void startRecording();
void stopRecording();
void captureAudio();
void sendBufferedAudio();

// ========= Command Callback =========
class AppCommandCallback : public CommandCallback {
public:
    void onCommandReceived(const char* command) override {
        String cmd = String(command);

        if (cmd.startsWith("CMD_START")) {
            if (!isRecording) {
                startRecording();
            }
        } else if (cmd == "CMD_STOP") {
            if (isRecording) {
                stopRecording();
            }
        } else if (cmd == "CMD_STATUS") {
            Serial.printf("Status: recording=%d, samples=%d\n",
                          isRecording, (int)audio_write_index);
        }
    }
};

AppCommandCallback commandCallback;

// ========= Setup =========
void setup() {
    Serial.begin(115200);
    delay(2000);

    Serial.println("\n================================");
    Serial.println("WearableMic - Mic Only");
    Serial.println("================================\n");

    // GPIO
    pinMode(BUTTON_PIN, INPUT_PULLUP);
    pinMode(LED_PIN, OUTPUT);
    digitalWrite(LED_PIN, LOW);

    // Allocate audio buffer (PSRAM preferred)
    size_t bufferBytes = MAX_SAMPLES * sizeof(int16_t);
    Serial.printf("Allocating audio buffer: %d samples (%d bytes)\n",
                  MAX_SAMPLES, (int)bufferBytes);

    if (psramFound()) {
        Serial.println("PSRAM detected, allocating in PSRAM");
        audio_buffer = (int16_t*)ps_malloc(bufferBytes);
    } else {
        Serial.println("No PSRAM, allocating in internal RAM");
        audio_buffer = (int16_t*)malloc(bufferBytes);
    }

    if (!audio_buffer) {
        Serial.println("Failed to allocate audio buffer! Halting.");
        while (true) { delay(1000); }
    }
    memset(audio_buffer, 0, bufferBytes);
    Serial.printf("Audio buffer allocated: %d samples (~%.1fs)\n",
                  MAX_SAMPLES, (float)MAX_SAMPLES / SAMPLE_RATE);

    // Initialize mic
    if (!micManager.begin()) {
        Serial.println("Failed to initialize microphone! Halting.");
        while (true) { delay(1000); }
    }

    // Initialize BLE
    bleManager.setCommandCallback(&commandCallback);
    if (!bleManager.begin("WearableMic")) {
        Serial.println("Failed to initialize BLE! Halting.");
        while (true) { delay(1000); }
    }

    Serial.println("\nReady! Press button or send BLE command to record.\n");
    Serial.printf("PSRAM: %d bytes, Free heap: %d bytes\n",
                  ESP.getPsramSize(), ESP.getFreeHeap());
}

// ========= Main Loop =========
void loop() {
    // Button: press to record, release to stop (debounced)
    bool buttonPressed = (digitalRead(BUTTON_PIN) == LOW);

    if (buttonPressed != lastButtonState) {
        lastDebounceTime = millis();
    }
    lastButtonState = buttonPressed;

    if ((millis() - lastDebounceTime) > DEBOUNCE_MS && buttonPressed != stableButtonState) {
        stableButtonState = buttonPressed;

        if (stableButtonState && !isRecording && bleManager.isConnected()) {
            startRecording();
        } else if (!stableButtonState && isRecording) {
            stopRecording();
        }
    }

    // Capture audio to local buffer while recording
    if (isRecording) {
        captureAudio();
    }

    delay(5);
}

// ========= Recording Functions =========

void startRecording() {
    Serial.println("Recording started");
    isRecording = true;
    recordStartTime = millis();
    audio_write_index = 0;
    digitalWrite(LED_PIN, HIGH);

    // Tell Mac app we're listening so it can show "Listening..." overlay
    if (bleManager.isConnected()) {
        bleManager.sendNotification("BUTTON_DOWN");
    }
}

void captureAudio() {
    int16_t samples[CHUNK_SIZE];
    int samplesRead = micManager.readSamples(samples, CHUNK_SIZE);

    if (samplesRead > 0) {
        for (int i = 0; i < samplesRead && audio_write_index < MAX_SAMPLES; i++) {
            audio_buffer[audio_write_index++] = samples[i];
        }

        if (audio_write_index >= MAX_SAMPLES) {
            Serial.println("Max recording duration reached");
            stopRecording();
        }
    }
}

void stopRecording() {
    isRecording = false;
    digitalWrite(LED_PIN, LOW);

    float duration = (millis() - recordStartTime) / 1000.0;
    Serial.printf("Recording stopped: %.1fs (%d samples)\n",
                  duration, (int)audio_write_index);

    // Send buffered audio over BLE (store-and-forward)
    if (bleManager.isConnected() && audio_write_index > 0) {
        sendBufferedAudio();
    }
}

void sendBufferedAudio() {
    size_t totalBytes = audio_write_index * sizeof(int16_t);
    size_t chunkBytes = 480;  // Near MTU limit (512 - overhead)
    uint8_t* ptr = (uint8_t*)audio_buffer;

    Serial.printf("Sending %d bytes over BLE...\n", (int)totalBytes);

    bleManager.sendNotification("RECORDING_START");
    delay(100);  // Let marker flush before audio data

    size_t bytesSent = 0;
    int packetCount = 0;
    unsigned long startMs = millis();

    for (size_t offset = 0; offset < totalBytes; offset += chunkBytes) {
        size_t len = chunkBytes;
        if (offset + len > totalBytes) {
            len = totalBytes - offset;
        }

        bleManager.sendAudioData(ptr + offset, len);
        bytesSent += len;
        packetCount++;

        // 30ms pacing — BLE notify queue drops packets if sent faster
        delay(30);
    }

    delay(100);  // Let final audio packet flush
    bleManager.sendNotification("RECORDING_END");
    delay(200);  // Let end marker flush before returning

    unsigned long elapsed = millis() - startMs;
    Serial.printf("BLE transfer complete: %d packets, %d bytes in %lums\n",
                  packetCount, (int)bytesSent, elapsed);
}
