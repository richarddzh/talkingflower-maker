#pragma once

#include <stdint.h>

typedef struct {
    uint32_t count, clipped;
    int lo, hi;
    int64_t sum;
    uint64_t squares;
} levels_t;

typedef enum {
    MIC_RESPONSE, MIC_NO_BASELINE, MIC_FLAT, MIC_CLIPPED, MIC_WRONG_SLOT,
    MIC_HIGH_NOISE, MIC_WEAK_RESPONSE,
} mic_result_t;

void levels_add(levels_t *s, int16_t v);
double levels_rms(const levels_t *s);
mic_result_t levels_compare(const levels_t *quiet, const levels_t *voice, const levels_t *right);
