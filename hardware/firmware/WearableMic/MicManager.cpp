/*
 * MicManager.cpp - INMP441 I2S Microphone Manager Implementation
 * 32-bit I2S read -> right-shift 12 (16x boost) -> clamp to 16-bit
 */

#include "MicManager.h"
#include <Arduino.h>

MicManager::MicManager() : _initialized(false), _i2sPort(I2S_PORT_MIC) {
}

MicManager::~MicManager() {
    end();
}

bool MicManager::begin() {
    if (_initialized) {
        return true;
    }

    configureI2S();
    _initialized = true;
    Serial.println("Microphone I2S configured");
    return true;
}

void MicManager::end() {
    if (_initialized) {
        i2s_driver_uninstall(_i2sPort);
        _initialized = false;
    }
}

void MicManager::configureI2S() {
    i2s_config_t i2s_config_mic = {
        .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX),
        .sample_rate = SAMPLE_RATE,
        .bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT,  // INMP441 outputs 32-bit
        .channel_format = I2S_CHANNEL_FMT_ONLY_LEFT,    // Mono (L/R pin to GND)
        .communication_format = I2S_COMM_FORMAT_STAND_I2S,
        .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
        .dma_buf_count = 4,
        .dma_buf_len = BUFFER_SIZE,
        .use_apll = false,
        .tx_desc_auto_clear = false,
        .fixed_mclk = 0
    };

    i2s_pin_config_t pin_config_mic = {
        .bck_io_num = I2S_MIC_SCK,
        .ws_io_num = I2S_MIC_WS,
        .data_out_num = I2S_PIN_NO_CHANGE,
        .data_in_num = I2S_MIC_SD
    };

    i2s_driver_install(_i2sPort, &i2s_config_mic, 0, NULL);
    i2s_set_pin(_i2sPort, &pin_config_mic);
    i2s_zero_dma_buffer(_i2sPort);
}

int MicManager::readSamples(int16_t* buffer, size_t maxSamples) {
    if (!_initialized || !buffer || maxSamples == 0) {
        return -1;
    }

    // Stack-allocated temp buffer avoids heap allocation in hot path
    int32_t tempBuffer[CHUNK_SIZE];
    size_t readSize = (maxSamples > CHUNK_SIZE ? CHUNK_SIZE : maxSamples) * sizeof(int32_t);
    size_t bytesRead = 0;

    esp_err_t result = i2s_read(_i2sPort, tempBuffer, readSize, &bytesRead, 100);

    if (result != ESP_OK || bytesRead == 0) {
        return -1;
    }

    int samplesRead = bytesRead / sizeof(int32_t);
    for (int i = 0; i < samplesRead; i++) {
        // Right-shift 12 instead of 16 = 16x volume boost
        int32_t sample = tempBuffer[i] >> 12;

        // Hard limiter to prevent clipping distortion
        if (sample > 32767) sample = 32767;
        if (sample < -32768) sample = -32768;

        buffer[i] = (int16_t)sample;
    }

    return samplesRead;
}
