/*
 * config.h - Pin definitions and configuration for Jarvis BLE mic test.
 * UUIDs match firmware/WearableMic/ so the existing Mac app can talk to this
 * device unchanged if/when we integrate it later.
 */

#ifndef CONFIG_H
#define CONFIG_H

// ========= Jarvis GPIO pins =========
#define BUTTON_PIN 13   // IO13 -> SW4 (active low, INPUT_PULLUP)
#define LED_PIN    39   // IO39 -> blue LED (HIGH = on)

// I2S SPH0645 microphone
#define I2S_MIC_SCK 5   // IO5 - BCLK
#define I2S_MIC_WS  6   // IO6 - WS / LRCLK
#define I2S_MIC_SD  4   // IO4 - DATA

// ========= I2S config =========
#define I2S_PORT_MIC  I2S_NUM_0
#define SAMPLE_RATE   16000   // Whisper native
#define BUFFER_SIZE   256     // DMA buffer size (samples)
#define CHUNK_SIZE    256     // samples per mic-read chunk

// ========= Audio buffer =========
#define MAX_RECORD_SECONDS 10
#define MAX_SAMPLES        (SAMPLE_RATE * MAX_RECORD_SECONDS)

// ========= BLE UUIDs (identical to firmware/WearableMic/) =========
#define SERVICE_UUID        "4fafc201-1fb5-459e-8fcc-c5c9c331914b"
#define CHAR_AUDIO_TX_UUID  "beb5483e-36e1-4688-b7f5-ea07361b26a8"   // notify
#define CHAR_AUDIO_RX_UUID  "8d8218b6-97bc-4527-a8db-13094ac06b1d"   // write (commands)

#endif
