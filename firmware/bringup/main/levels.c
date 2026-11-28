#include "levels.h"

#include <math.h>

void levels_add(levels_t *s, int16_t v)
{
    if (!s->count || v < s->lo) s->lo = v;
    if (!s->count || v > s->hi) s->hi = v;
    s->count++;
    s->sum += v;
    s->squares += (int32_t)v * v;
    s->clipped += v >= 32440 || v <= -32440;
}

double levels_rms(const levels_t *s)
{
    if (!s->count) return 0;
    double mean = (double)s->sum / s->count;
    return sqrt(fmax(0, (double)s->squares / s->count - mean * mean));
}

mic_result_t levels_compare(const levels_t *quiet, const levels_t *voice, const levels_t *right)
{
    if (!quiet->count || !voice->count || !right->count) return MIC_NO_BASELINE;
    double q = levels_rms(quiet), v = levels_rms(voice);
    if (levels_rms(right) > fmax(8, v * 0.5) || fabs((double)right->sum / right->count) > 1024)
        return MIC_WRONG_SLOT;
    if (voice->clipped || quiet->clipped) return MIC_CLIPPED;
    if (voice->hi - voice->lo <= 1 || quiet->hi == quiet->lo) return MIC_FLAT;
    if (q > 1024 || fabs((double)quiet->sum / quiet->count) > 8192 ||
        fabs((double)voice->sum / voice->count) > 8192) return MIC_HIGH_NOISE;
    if (v < 16 || v < 2 * q) return MIC_WEAK_RESPONSE;
    return MIC_RESPONSE;
}
