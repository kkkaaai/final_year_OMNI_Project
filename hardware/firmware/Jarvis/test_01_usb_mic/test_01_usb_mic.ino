/*
 * test_01_usb_mic.ino
 * Jarvis PCB — microphone smoke test over USB CDC.
 *
 * Flow:
 *   1. Hold SW4 (IO13) to start recording, release to stop.
 *   2. LED on IO39 is on while recording.
 *   3. On stop, the sketch streams a text header + raw 16-bit PCM + end marker
 *      over USB CDC (Serial) to the host. `scripts/mic_check.py` picks it up,
 *      saves a WAV, and transcribes it.
 *
 * Arduino IDE settings:
 *   - Board:              "ESP32S3 Dev Module"  (or your Jarvis variant)
 *   - USB CDC On Boot:    Enabled
 *   - USB Mode:           Hardware CDC and JTAG
 *   - Flash Size:         16MB
 *   - PSRAM:              OPI PSRAM
 *   - Upload Mode:        UART0 / Hardware CDC
 */

#include <driver/i2s.h>
#include <esp32-hal-psram.h>

// ---- Jarvis pin map (see Jarvis_PCB_Pin_Map.md) ----
static const int MIC_BCLK   = 5;    // IO5  -> SPH0645 BCLK
static const int MIC_WS     = 6;    // IO6  -> SPH0645 WS (LRCLK)
static const int MIC_DATA   = 4;    // IO4  -> SPH0645 DATA
static const int BTN_RECORD = 13;   // IO13 -> SW4 (active low, to GND)
static const int LED_REC    = 39;   // IO39 -> blue recording LED (active high)

// ---- Audio config ----
static const int      SAMPLE_RATE   = 16000;
static const size_t   DMA_BUF_COUNT = 4;
static const size_t   DMA_BUF_LEN   = 256;
static const size_t   CHUNK_SAMPLES = 256;
static const uint32_t MAX_SECONDS   = 10;
static const size_t   MAX_SAMPLES   = SAMPLE_RATE * MAX_SECONDS;

// SPH0645 has a huge DC bias (~-260M counts) that saturates any straight shift.
// We subtract the per-buffer mean first, then right-shift the AC residual into
// int16 range. Lower shift = louder. Typical speech swing is ~4-8M counts after
// DC removal, so >>9 maps ~50% of range; tune down to 8 for quiet voices.
static const int SPH0645_SHIFT = 9;

static const i2s_port_t I2S_MIC = I2S_NUM_0;

int16_t* audio_buffer = nullptr;
size_t   audio_write  = 0;

bool          isRecording    = false;
bool          lastBtn        = false;
bool          stableBtn      = false;
unsigned long lastDebounceMs = 0;
const unsigned long DEBOUNCE_MS = 30;

void configureMic() {
    i2s_config_t cfg = {
        .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX),
        .sample_rate = SAMPLE_RATE,
        .bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT,
        .channel_format = I2S_CHANNEL_FMT_ONLY_LEFT,   // SEL pin tied to GND on Jarvis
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

int readPCM(int16_t* out, size_t maxSamples) {
    int32_t tmp[CHUNK_SAMPLES];
    size_t want = (maxSamples > CHUNK_SAMPLES ? CHUNK_SAMPLES : maxSamples) * sizeof(int32_t);
    size_t bytesRead = 0;

    if (i2s_read(I2S_MIC, tmp, want, &bytesRead, 100) != ESP_OK || bytesRead == 0) {
        return 0;
    }

    int n = bytesRead / sizeof(int32_t);

    int64_t sum = 0;
    for (int i = 0; i < n; i++) sum += tmp[i];
    int32_t dc = (int32_t)(sum / n);

    for (int i = 0; i < n; i++) {
        int32_t s = (tmp[i] - dc) >> SPH0645_SHIFT;
        if (s > 32767)  s = 32767;
        if (s < -32768) s = -32768;
        out[i] = (int16_t)s;
    }
    return n;
}

void startRecording() {
    isRecording = true;
    audio_write = 0;
    digitalWrite(LED_REC, HIGH);
    Serial.println("EVT BUTTON_DOWN");
}

void stopRecording() {
    isRecording = false;
    digitalWrite(LED_REC, LOW);

    size_t bytes = audio_write * sizeof(int16_t);
    Serial.printf("EVT AUDIO_START sr=%d bits=16 ch=1 bytes=%u\n",
                  SAMPLE_RATE, (unsigned)bytes);
    if (bytes > 0) {
        Serial.write((const uint8_t*)audio_buffer, bytes);
    }
    Serial.println();                  // clean line break after binary payload
    Serial.println("EVT AUDIO_END");
    Serial.flush();
}

void setup() {
    Serial.begin(115200);
    delay(1500);                       // give USB CDC time to enumerate
    Serial.println();
    Serial.println("Jarvis USB mic test — boot");
    Serial.println("EVT HELLO version=1 device=jarvis fw=0.1");

    pinMode(BTN_RECORD, INPUT_PULLUP);
    pinMode(LED_REC, OUTPUT);
    digitalWrite(LED_REC, LOW);

    size_t bufBytes = MAX_SAMPLES * sizeof(int16_t);
    if (psramFound()) {
        audio_buffer = (int16_t*)ps_malloc(bufBytes);
        Serial.printf("PSRAM buffer: %u bytes\n", (unsigned)bufBytes);
    } else {
        audio_buffer = (int16_t*)malloc(bufBytes);
        Serial.printf("Internal RAM buffer: %u bytes\n", (unsigned)bufBytes);
    }
    if (!audio_buffer) {
        Serial.println("ERR audio buffer allocation failed");
        while (true) delay(1000);
    }
    memset(audio_buffer, 0, bufBytes);

    configureMic();
    Serial.printf("READY sr=%d max_s=%u\n", SAMPLE_RATE, (unsigned)MAX_SECONDS);
    Serial.println("Press and hold SW4 to record; release to transmit.");
}

void loop() {
    bool pressed = (digitalRead(BTN_RECORD) == LOW);

    if (pressed != lastBtn) {
        lastDebounceMs = millis();
    }
    lastBtn = pressed;

    if ((millis() - lastDebounceMs) > DEBOUNCE_MS && pressed != stableBtn) {
        stableBtn = pressed;
        if (stableBtn && !isRecording) {
            startRecording();
        } else if (!stableBtn && isRecording) {
            stopRecording();
        }
    }

    if (isRecording) {
        int16_t chunk[CHUNK_SAMPLES];
        int n = readPCM(chunk, CHUNK_SAMPLES);
        for (int i = 0; i < n && audio_write < MAX_SAMPLES; i++) {
            audio_buffer[audio_write++] = chunk[i];
        }
        if (audio_write >= MAX_SAMPLES) {
            Serial.println("EVT MAX_DURATION");
            stopRecording();
        }
    }

    delay(2);
}
