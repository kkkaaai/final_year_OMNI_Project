/*
 * config.h - Pin definitions and configuration constants
 * WearableMic - Mic-only BLE streaming device
 */

#ifndef CONFIG_H
#define CONFIG_H

// ========= GPIO Pins =========
#define BUTTON_PIN 7    // Active LOW, INPUT_PULLUP
#define LED_PIN    8    // HIGH = recording

// I2S Microphone Pins (INMP441)
#define I2S_MIC_SCK 6   // Bit Clock
#define I2S_MIC_WS  5   // Word Select
#define I2S_MIC_SD  4   // Serial Data

// ========= I2S Configuration =========
#define I2S_PORT_MIC  I2S_NUM_0
#define SAMPLE_RATE   8000   // 8 kHz (reduced from 16k for BLE bandwidth)
#define BUFFER_SIZE   256    // DMA buffer size
#define CHUNK_SIZE    128    // Samples per BLE packet (= 256 bytes)

// ========= Audio Buffer Configuration =========
#define MAX_RECORD_SECONDS 10
#define MAX_SAMPLES        (SAMPLE_RATE * MAX_RECORD_SECONDS)  // 80,000

// ========= BLE UUIDs =========
#define SERVICE_UUID        "4fafc201-1fb5-459e-8fcc-c5c9c331914b"
#define CHAR_AUDIO_TX_UUID  "beb5483e-36e1-4688-b7f5-ea07361b26a8"  // Notify (ESP32 -> Phone)
#define CHAR_AUDIO_RX_UUID  "8d8218b6-97bc-4527-a8db-13094ac06b1d"  // Write  (Phone -> ESP32)

#endif // CONFIG_H
