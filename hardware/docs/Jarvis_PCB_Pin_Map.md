# Jarvis PCB — Complete ESP32-S3 Pin Map

## ESP32-S3-WROOM-1-N16R8 (U2) — All GPIO Connections

| ESP32 Pin # | GPIO | Net Name | Connected To | Function |
|-------------|------|----------|-------------|----------|
| 2 | 3V3 | +3V3 | Power rail | 3.3V power input |
| 1, 40, 41 | GND | GND | Ground | Ground |
| 3 | EN | EN | R1 (10k pull-up to 3V3), C1 (1uF), SW1 | Reset (active low) |
| 4 | IO4 | I2S_DATA | MK1 pin 6 (DATA), R16 (100k to GND) | **Microphone I2S data input** |
| 5 | IO5 | I2S_CLK | MK1 pin 4 (BCLK) | **Microphone I2S bit clock** |
| 6 | IO6 | I2S_WS | MK1 pin 1 (WS) | **Microphone I2S word select (LRCLK)** |
| 7 | IO7 | GATE_Motor | Q1 gate (via R7 10k pull-down to GND) | **Motor driver MOSFET gate** |
| 8 | IO15 | BCLK_SP | U1 pin 16 (BCLK) | **Speaker amplifier I2S bit clock** |
| 9 | IO16 | LRCLK_SP | U1 pin 14 (LRCLK) | **Speaker amplifier I2S word select** |
| 10 | IO17 | DIN_SP | U1 pin 1 (DIN) | **Speaker amplifier I2S data output** |
| 11 | IO18 | SD_MODE | U1 pin 4 (~SD_MODE) | **Speaker amplifier shutdown (active low)** |
| 12 | IO8 | — | Unconnected | Available |
| 13 | USB_D- | Net-(U2-USB_D-) | R5 (22Ω) → USB-C D- | USB data minus |
| 14 | USB_D+ | Net-(U2-USB_D+) | R6 (22Ω) → USB-C D+ | USB data plus |
| 15 | IO3 | — | Unconnected | Available |
| 16 | IO46 | — | Unconnected | Available |
| 17 | IO9 | — | Unconnected | Available |
| 18 | IO10 | — | Unconnected | Available |
| 19 | IO11 | SCL | R15 (4.7k pull-up), U4 pin 7 (SCL) | **I2C clock (MAX17048 fuel gauge)** |
| 20 | IO12 | SDA | R14 (4.7k pull-up), U4 pin 8 (SDA) | **I2C data (MAX17048 fuel gauge)** |
| 21 | IO13 | Start_recording | SW4 pin 1 (to GND) | **Recording button (active low)** |
| 22 | IO14 | ALRT | R13 (10k pull-up), U4 pin 5 (ALRT), D3 cathode | **Battery low alert (active low, open-drain)** |
| 23 | IO21 | — | Unconnected | Available |
| 24 | IO47 | — | Unconnected | Available |
| 25 | IO48 | — | Unconnected | Available |
| 26 | IO45 | — | Unconnected | Available |
| 27 | IO0 | BOOT | R2 (10k pull-up), SW2 (to GND) | Boot mode select |
| 28 | IO35 | — | Unconnected (PSRAM) | Reserved for PSRAM |
| 29 | IO36 | — | Unconnected (PSRAM) | Reserved for PSRAM |
| 30 | IO37 | — | Unconnected (PSRAM) | Reserved for PSRAM |
| 31 | IO38 | — | Unconnected | Available |
| 32 | IO39 | Net-(U2-IO39) | R17 (100Ω) → D5 (Blue LED) → GND | **Recording indicator LED** |
| 33 | IO40 | — | Unconnected | Available |
| 34 | IO41 | — | Unconnected | Available |
| 35 | IO42 | — | Unconnected | Available |
| 36 | RXD0 | — | Unconnected | Available (UART0 RX) |
| 37 | TXD0 | — | Unconnected | Available (UART0 TX) |
| 38 | IO1 | — | Unconnected | Available |
| 39 | IO2 | — | Unconnected | Available |

---

## Pin Definitions for Arduino/ESP-IDF Code

```cpp
// ============================================
// Jarvis PCB — Pin Definitions
// ============================================

// --- I2S Microphone (SPH0645LM4H) ---
#define MIC_I2S_BCLK      5    // IO5  - Bit clock
#define MIC_I2S_WS        6    // IO6  - Word select (LRCLK)
#define MIC_I2S_DATA      4    // IO4  - Data input (with 100k pull-down R16)

// --- I2S Speaker Amplifier (MAX98357A) ---
#define SPK_I2S_BCLK      15   // IO15 - Bit clock
#define SPK_I2S_LRCLK     16   // IO16 - Word select (LRCLK)
#define SPK_I2S_DIN       17   // IO17 - Data output
#define SPK_SD_MODE       18   // IO18 - Shutdown (LOW=shutdown, HIGH=active)

// --- I2C Bus (MAX17048 Battery Fuel Gauge) ---
#define I2C_SCL           11   // IO11 - Clock (4.7k pull-up)
#define I2C_SDA           12   // IO12 - Data  (4.7k pull-up)
// MAX17048 I2C address: 0x36

// --- Motor Driver (AO3400A N-MOSFET) ---
#define MOTOR_GATE        7    // IO7  - MOSFET gate (10k pull-down)

// --- Buttons ---
#define BTN_RESET         -1   // EN pin (hardware reset, not a GPIO)
#define BTN_BOOT          0    // IO0  - Boot button (active low, 10k pull-up)
#define BTN_RECORD        13   // IO13 - Start recording (active low to GND)

// --- LEDs ---
#define LED_RECORDING     39   // IO39 - Blue LED  (HIGH=on)
// D2 (Red)  - USB power indicator (hardwired to VBUS, not GPIO controlled)
// D3 (Red)  - Battery low (hardwired to ALRT, not GPIO controlled)
// D4 (Green) - Power on (hardwired to +3V3, not GPIO controlled)

// --- Battery Monitoring ---
#define BATT_ALRT         14   // IO14 - Battery low alert (active low, open-drain, 10k pull-up)

// --- USB ---
// USB D- = IO19 (internal), USB D+ = IO20 (internal)
// Directly connected to USB-C via 22Ω resistors (R5, R6)

// --- Available GPIOs (unused) ---
// IO1, IO2, IO3, IO8, IO9, IO10, IO21
// IO38, IO40, IO41, IO42, IO45, IO46, IO47, IO48
// TXD0 (IO43), RXD0 (IO44)
// Note: IO35, IO36, IO37 are reserved for PSRAM — do NOT use
```

---

## Peripheral Connections Summary

### SPH0645LM4H Microphone (MK1)
| Mic Pin | Name | Connected To |
|---------|------|-------------|
| 1 | WS | IO6 |
| 2 | SEL | GND (Left channel) |
| 3 | GND | GND |
| 4 | BCLK | IO5 |
| 5 | VDD | +3V3 |
| 6 | DATA | IO4 (with R16 100k pull-down) |

### MAX98357A Amplifier (U1)
| Amp Pin | Name | Connected To |
|---------|------|-------------|
| 1 | DIN | IO17 |
| 2 | GAIN_SLOT | SYS_PWR (15dB gain) |
| 3 | GND | GND |
| 4 | ~SD_MODE | IO18 |
| 7 | VDD | SYS_PWR |
| 8 | VDD | SYS_PWR |
| 9 | OUTP | J1 pin 1 (Speaker +) |
| 10 | OUTN | J1 pin 2 (Speaker -) |
| 14 | LRCLK | IO16 |
| 16 | BCLK | IO15 |

### MAX17048 Battery Fuel Gauge (U4)
| FG Pin | Name | Connected To |
|--------|------|-------------|
| 1 | CTG | GND |
| 2 | CELL | BAT_IN |
| 3 | Vdd | BAT_IN |
| 4 | GND | GND |
| 5 | ALRT | IO14, R13 (10k pull-up), D3 cathode |
| 6 | QSTRT | GND |
| 7 | SCL | IO11, R15 (4.7k pull-up) |
| 8 | SDA | IO12, R14 (4.7k pull-up) |

### MCP73831 Battery Charger (U3)
| Chg Pin | Name | Connected To |
|---------|------|-------------|
| 1 | STAT | D2 cathode (charge status LED) |
| 2 | VSS | GND |
| 3 | VBAT | BAT_IN |
| 4 | VDD | VBUS |
| 5 | PROG | R12 (8kΩ to GND → 125mA charge) |

### Power Switch (SW3 — PCM12 SPDT)
| Pin | Name | Connected To |
|-----|------|-------------|
| 1 | A | SYS_PWR |
| 2 | B (common) | BAT_IN |
| 3 | C | Unconnected |
Left position = ON (BAT_IN → SYS_PWR), Right position = OFF

### Motor Driver
```
IO7 → R7 (10k pull-down) → Q1 Gate (AO3400A)
Q1 Drain → D1 anode (flyback diode) → Motor (M1) → +3V3
Q1 Source → GND
D1 cathode → +3V3
```
