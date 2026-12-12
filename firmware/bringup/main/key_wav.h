#pragma once

#include <stdbool.h>
#include <stdint.h>

enum { MIC_RATE = 16000, MIC_BLOCK = 128 };
typedef struct {
    char riff[4]; uint32_t riff_bytes; char wave[4], fmt[4];
    uint32_t fmt_bytes; uint16_t codec, channels; uint32_t rate, byte_rate;
    uint16_t align, bits; char data[4]; uint32_t data_bytes;
} wav_header_t;
_Static_assert(sizeof(wav_header_t) == 44, "PCM WAV header layout");

static inline wav_header_t mic_wav_header(uint32_t samples)
{
    return (wav_header_t){"RIFF", 36 + samples * 2, "WAVE", "fmt ", 16, 1, 1,
                          MIC_RATE, MIC_RATE * 2, 2, 16, "data", samples * 2};
}

bool mic_stream_start(void);
bool mic_stream_read(int16_t pcm[MIC_BLOCK]);
bool mic_bench_stimulus(void);
void mic_stream_stop(void);

typedef enum { KEY_WAV_ERROR, KEY_WAV_EXIT, KEY_WAV_DROP, KEY_WAV_KEEP } key_wav_result_t;
key_wav_result_t key_wav_take(const char *path, unsigned timed_ms);
