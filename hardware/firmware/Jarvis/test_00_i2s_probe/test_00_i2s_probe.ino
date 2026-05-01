/*
 * test_00_i2s_probe.ino
 * Jarvis PCB — I2S microphone diagnostic.
 *
 * No button, no buffering. Continuously reads the SPH0645 over I2S and prints
 * raw 32-bit sample stats (min / max / mean / first 4 samples in hex) every
 * 500 ms so we can tell the difference between:
 *   - working mic: min/max swing by thousands of counts, mean near zero-ish
 *   - dead mic:    constant values (all 0, all 0x80000000, etc.)
 *
 * Same Arduino IDE board settings as test_01_usb_mic.
 */

#include <driver/i2s.h>

// ---- Jarvis pin map ----
static const int MIC_BCLK = 5;
static const int MIC_WS   = 6;
static const int MIC_DATA = 4;

static const int    SAMPLE_RATE   = 16000;
static const size_t DMA_BUF_COUNT = 4;
static const size_t DMA_BUF_LEN   = 256;
static const size_t CHUNK_SAMPLES = 256;

static const i2s_port_t I2S_MIC = I2S_NUM_0;

void configureMic() {
    i2s_config_t cfg = {
        .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX),
        .sample_rate = SAMPLE_RATE,
        .bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT,
        .channel_format = I2S_CHANNEL_FMT_ONLY_LEFT,
        .communication_format = I2S_COMM_FORMAT_STAND_I2S,
        .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
        .dma_buf_count = DMA_BUF_COUNT,
        .dma_buf_len = DMA_BUF_LEN,
        .use_apll = false,
        .tx_desc_auto_clear = false,
        .fixed_mclk = 0,
    };
    i2s_pin_config_t pins = {
        .bck_io_num = MIC_BCLK,
        .ws_io_num = MIC_WS,
        .data_out_num = I2S_PIN_NO_CHANGE,
        .data_in_num = MIC_DATA,
    };
    i2s_driver_install(I2S_MIC, &cfg, 0, nullptr);
    i2s_set_pin(I2S_MIC, &pins);
    i2s_zero_dma_buffer(I2S_MIC);
}

void setup() {
    Serial.begin(115200);
    delay(1500);
    Serial.println();
    Serial.println("Jarvis I2S probe — configuring mic...");
    configureMic();
    Serial.println("Mic configured. Streaming stats every 500ms.");
    Serial.println("Expect nonzero min/max swing and some variance when you speak.");
}

void loop() {
    int32_t buf[CHUNK_SAMPLES];
    size_t bytesRead = 0;

    if (i2s_read(I2S_MIC, buf, sizeof(buf), &bytesRead, 100) != ESP_OK || bytesRead == 0) {
        Serial.println("i2s_read: no data");
        delay(500);
        return;
    }

    int n = bytesRead / sizeof(int32_t);
    int32_t vmin = buf[0], vmax = buf[0];
    int64_t vsum = 0;
    for (int i = 0; i < n; i++) {
        if (buf[i] < vmin) vmin = buf[i];
        if (buf[i] > vmax) vmax = buf[i];
        vsum += buf[i];
    }
    int32_t vmean = (int32_t)(vsum / n);

    Serial.printf("n=%d  min=%11ld  max=%11ld  mean=%11ld  swing=%11ld  raw[0..3]=%08lx %08lx %08lx %08lx\n",
                  n,
                  (long)vmin, (long)vmax, (long)vmean, (long)(vmax - vmin),
                  (unsigned long)buf[0], (unsigned long)buf[1],
                  (unsigned long)buf[2], (unsigned long)buf[3]);

    delay(500);
}
