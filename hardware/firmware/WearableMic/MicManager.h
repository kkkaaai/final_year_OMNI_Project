/*
 * MicManager.h - INMP441 I2S Microphone Manager
 * Reads 32-bit I2S data, converts to 16-bit PCM with 16x volume boost
 */

#ifndef MIC_MANAGER_H
#define MIC_MANAGER_H

#include <driver/i2s.h>
#include "config.h"

class MicManager {
public:
    MicManager();
    ~MicManager();

    bool begin();
    void end();

    // Read 16-bit PCM samples into buffer. Returns number of samples read, or -1 on error.
    int readSamples(int16_t* buffer, size_t maxSamples);

private:
    void configureI2S();
    bool _initialized;
    i2s_port_t _i2sPort;
};

#endif // MIC_MANAGER_H
