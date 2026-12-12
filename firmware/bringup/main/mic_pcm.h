#pragma once

#include <stdint.h>

// INMP441 left-aligned 24-bit I2S -> shared 16 kHz, signed PCM16 for storage/transport.
enum { MIC_PCM_GAIN = 16, MIC_PCM_KNEE = 24576 };
typedef struct { int32_t dc; } mic_pcm_t;

static inline int16_t mic_pcm_sample(mic_pcm_t *state, int32_t slot)
{
    int32_t ac = (slot >> 8) - state->dc;
    state->dc += ac / 128; // ~20 Hz DC blocker at 16 kHz.
    int32_t v = ac * MIC_PCM_GAIN / 256;
    int32_t mag = v < 0 ? -v : v;
    if (mag <= MIC_PCM_KNEE) return (int16_t)v;
    int32_t excess = mag - MIC_PCM_KNEE;
    int32_t room = INT16_MAX - MIC_PCM_KNEE;
    mag = MIC_PCM_KNEE + (int32_t)((int64_t)room * excess / (room + excess));
    return (int16_t)(v < 0 ? -mag : mag);
}
