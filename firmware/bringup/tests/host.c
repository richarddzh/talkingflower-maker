#include "levels.h"
#include "mic_pcm.h"
#include "probe.h"

#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>

static levels_t alternating(int16_t a, int16_t b)
{
    levels_t v = {0};
    for (int i = 0; i < 16000; i++) levels_add(&v, i % 2 ? a : b);
    return v;
}

static void check_levels(void)
{
    levels_t quiet = alternating(-5, 5), voice = alternating(200, 600);
    levels_t off = alternating(0, 0), empty = {0};
    assert(levels_rms(&voice) == 200); // DC must not count as a voice response.
    assert(levels_compare(&empty, &voice, &off) == MIC_NO_BASELINE);
    assert(levels_compare(&quiet, &voice, &off) == MIC_RESPONSE);
    assert(levels_compare(&quiet, &off, &off) == MIC_FLAT);
    assert(levels_compare(&off, &voice, &off) == MIC_FLAT);
    assert(levels_compare(&quiet, &off, &voice) == MIC_WRONG_SLOT);
    levels_t biased = alternating(16384, 16384);
    assert(levels_compare(&quiet, &voice, &biased) == MIC_WRONG_SLOT);
    assert(levels_compare(&quiet, &quiet, &off) == MIC_WEAK_RESPONSE);
    levels_t loud = alternating(-2048, 2048);
    assert(levels_compare(&loud, &loud, &off) == MIC_HIGH_NOISE);
    levels_t clipped = alternating(INT16_MIN, INT16_MAX);
    assert(clipped.clipped == 16000 && levels_rms(&clipped) == 32767.5);
    assert(levels_compare(&quiet, &clipped, &off) == MIC_CLIPPED);
}

static void check_probe(void)
{
    uint8_t bytes[512];
    for (unsigned i = 0; i < sizeof(bytes); ++i) bytes[i] = (uint8_t)i;
    const char *path = "TF000001.TMP";
    FILE *f = fopen(path, "wb");
    assert(f && fwrite("KEEP", 1, 4, f) == 4 && fclose(f) == 0);
    assert(!probe_file(path, bytes, sizeof(bytes)));
    f = fopen(path, "rb");
    char old[5] = {0};
    assert(f && fread(old, 1, 5, f) == 4 && !strcmp(old, "KEEP") && fclose(f) == 0);
    assert(remove(path) == 0);
    assert(probe_file(path, bytes, sizeof(bytes)));
    assert(!fopen(path, "rb") && errno == ENOENT);
}

int main(void)
{
    mic_pcm_t filter = {0};
    assert(mic_pcm_sample(&filter, 100 * 65536) == 1600);
    int16_t settled = 0;
    for (int i = 0; i < 2048; ++i) settled = mic_pcm_sample(&filter, 100 * 65536);
    assert(settled >= 0 && settled < 10);
    int16_t loud = mic_pcm_sample(&filter, INT32_MAX);
    assert(loud > MIC_PCM_KNEE && loud < INT16_MAX);
    assert(mic_pcm_sample(&filter, INT32_MIN) < -MIC_PCM_KNEE);
    check_levels();
    check_probe();
    puts("Host checks passed: signal decisions, exclusive create, binary verification and cleanup.");
    return 0;
}
