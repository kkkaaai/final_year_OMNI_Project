/*
 * MicManager.cpp — SPH0645LM4H I2S read with per-buffer DC removal.
 * The SPH0645 has a huge static DC bias (~ -260M counts on int32 frames);
 * subtracting the block mean before the right-shift prevents saturation.
 */

#include "MicManager.h"
#include <Arduino.h>

// Lower = louder. >>9 gives ~50% full-scale on normal speech.
static const int SPH0645_SHIFT = 9;

MicManager::MicManager() : _initialized(false), _i2sPort(I2S_PORT_MIC) {}

MicManager::~MicManager() { end(); }

bool MicManager::begin() {
    if (_initialized) return true;
    configureI2S();
    _initialized = true;
    Serial.println("SPH0645 I2S configured");
    return true;
}

void MicManager::end() {
    if (_initialized) {
        i2s_driver_uninstall(_i2sPort);
        _initialized = false;
    }
}

void MicManager::configureI2S() {
    i2s_config_t cfg = {
        .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX),
        .sample_rate = SAMPLE_RATE,
        .bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT,
        .channel_format = I2S_CHANNEL_FMT_ONLY_LEFT,   // SEL tied to GND
        .communication_format = I2S_COMM_FORMAT_STAND_I2S,
        .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
        .dma_buf_count = 4,
        .dma_buf_len = BUFFER_SIZE,
        .use_apll = false,
        .tx_desc_auto_clear = false,
        .fixed_mclk = 0
    };
    i2s_pin_config_t pins = {
        .bck_io_num = I2S_MIC_SCK,
        .ws_io_num = I2S_MIC_WS,
        .data_out_num = I2S_PIN_NO_CHANGE,
        .data_in_num = I2S_MIC_SD
    };
    i2s_driver_install(_i2sPort, &cfg, 0, NULL);
    i2s_set_pin(_i2sPort, &pins);
    i2s_zero_dma_buffer(_i2sPort);
}

int MicManager::readSamples(int16_t* buffer, size_t maxSamples) {
    if (!_initialized || !buffer || maxSamples == 0) return -1;

    int32_t tmp[CHUNK_SIZE];
    size_t want = (maxSamples > CHUNK_SIZE ? CHUNK_SIZE : maxSamples) * sizeof(int32_t);
    size_t bytesRead = 0;

    if (i2s_read(_i2sPort, tmp, want, &bytesRead, 100) != ESP_OK || bytesRead == 0) {
        return -1;
    }

    int n = bytesRead / sizeof(int32_t);

    int64_t sum = 0;
    for (int i = 0; i < n; i++) sum += tmp[i];
    int32_t dc = (int32_t)(sum / n);

    for (int i = 0; i < n; i++) {
        int32_t s = (tmp[i] - dc) >> SPH0645_SHIFT;
        if (s > 32767)  s = 32767;
        if (s < -32768) s = -32768;
        buffer[i] = (int16_t)s;
    }
    return n;
}
