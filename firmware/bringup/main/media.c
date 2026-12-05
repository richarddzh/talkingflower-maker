#include "media.h"
#include "diagnostics.h"

#include <stdlib.h>
#include <string.h>
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define MINIMP3_IMPLEMENTATION
#define MINIMP3_ONLY_MP3
#define MINIMP3_NO_SIMD
#include "minimp3.h"

extern const uint8_t wav_start[] asm("_binary_speaker_wav_start");
extern const uint8_t wav_end[] asm("_binary_speaker_wav_end");
extern const uint8_t mp3_start[] asm("_binary_speaker_mp3_start");
extern const uint8_t mp3_end[] asm("_binary_speaker_mp3_end");

typedef struct {
    FILE *file;
    const uint8_t *data;
    size_t left;
} source_t;

media_fixture_t media_fixture(media_format_t format)
{
    return format == MEDIA_MP3
        ? (media_fixture_t){mp3_start, mp3_end - mp3_start}
        : (media_fixture_t){wav_start, wav_end - wav_start};
}

static size_t read_source(source_t *s, void *out, size_t count)
{
    if (s->file) return fread(out, 1, count, s->file);
    if (count > s->left) count = s->left;
    memcpy(out, s->data, count);
    s->data += count;
    s->left -= count;
    return count;
}

static uint32_t le(const uint8_t *p, unsigned n)
{
    uint32_t result = 0;
    for (unsigned i = 0; i < n; ++i) result |= (uint32_t)p[i] << (8 * i);
    return result;
}

static bool skip(source_t *s, uint32_t count)
{
    uint8_t data[128];
    while (count) {
        size_t n = count < sizeof(data) ? count : sizeof(data);
        if (read_source(s, data, n) != n) return false;
        count -= n;
    }
    return true;
}

static bool decode_wav(source_t *s, size_t *frames)
{
    uint8_t header[16];
    if (read_source(s, header, 12) != 12 || memcmp(header, "RIFF", 4) ||
        memcmp(header + 8, "WAVE", 4)) return false;
    uint32_t remaining = le(header + 4, 4);
    if (remaining < 4) return false;
    remaining -= 4;
    unsigned rate = 0, channels = 0;
    while (remaining >= 8) {
        if (read_source(s, header, 8) != 8) return false;
        remaining -= 8;
        uint32_t size = le(header + 4, 4), pad = size & 1;
        if (size > remaining || pad > remaining - size) return false;
        remaining -= size + pad;
        if (!memcmp(header, "fmt ", 4)) {
            if (size < 16 || read_source(s, header, 16) != 16 || le(header, 2) != 1 ||
                le(header + 14, 2) != 16) return false;
            channels = le(header + 2, 2);
            rate = le(header + 4, 4);
            if ((channels != 1 && channels != 2) || le(header + 12, 2) != channels * 2 ||
                !skip(s, size - 16 + pad)) return false;
        } else if (!memcmp(header, "data", 4)) {
            if (!rate || !size || size % (2 * channels) || !audio_pcm_start(rate)) return false;
            uint8_t raw[512];
            int16_t pcm[256];
            while (size) {
                size_t n = size < sizeof(raw) ? size : sizeof(raw);
                if (read_source(s, raw, n) != n) return false;
                for (size_t i = 0; i < n / 2; ++i) pcm[i] = (int16_t)le(raw + i * 2, 2);
                size_t batch = n / (2 * channels);
                if (!audio_pcm_write(pcm, batch, channels)) return false;
                *frames += batch;
                size -= n;
            }
            return true;
        } else if (!skip(s, size + pad)) {
            return false;
        }
    }
    return false;
}

enum { MP3_INPUT = 8192, PCM_CHUNK = 2048, MP3_PCM_LIMIT = 60000 };
typedef struct {
    mp3dec_t decoder;
    int16_t pcm[MINIMP3_MAX_SAMPLES_PER_FRAME];
    uint8_t input[MP3_INPUT];
} mp3_work_t;

static bool decode_mp3(source_t *s, size_t *frames)
{
    mp3_work_t *work = malloc(sizeof(*work));
    int16_t *decoded[(MP3_PCM_LIMIT + PCM_CHUNK - 1) / PCM_CHUNK] = {0};
    if (!work) {
        puts("MP3: not enough RAM for the diagnostic clip");
        return false;
    }
    mp3dec_init(&work->decoder);
    size_t used = 0, pcm_count = 0;
    int rate = 0, channels = 0;
    int64_t began = esp_timer_get_time();
    bool ok = false;
    while (true) {
        used += read_source(s, work->input + used, sizeof(work->input) - used);
        if (!used) {
            ok = *frames > 0 && (!s->file || !ferror(s->file));
            break;
        }
        mp3dec_frame_info_t info = {0};
        int samples = mp3dec_decode_frame(&work->decoder, work->input, used, work->pcm, &info);
        if (info.frame_bytes <= 0 || (size_t)info.frame_bytes > used) break;
        if (samples > 0) {
            if (info.layer != 3 || (info.channels != 1 && info.channels != 2)) break;
            if (!rate) {
                rate = info.hz;
                channels = info.channels;
            }
            size_t n = (size_t)samples * info.channels;
            if (rate != info.hz || channels != info.channels) break;
            if (n > MP3_PCM_LIMIT - pcm_count) {
                puts("MP3: clip exceeds the diagnostic PCM buffer");
                break;
            }
            size_t i = 0;
            for (; i < n;) {
                size_t block = pcm_count / PCM_CHUNK, offset = pcm_count % PCM_CHUNK;
                if (!decoded[block]) decoded[block] = malloc(PCM_CHUNK * sizeof(int16_t));
                if (!decoded[block]) break;
                size_t count = n - i < PCM_CHUNK - offset ? n - i : PCM_CHUNK - offset;
                memcpy(decoded[block] + offset, work->pcm + i, count * sizeof(int16_t));
                i += count;
                pcm_count += count;
            }
            if (i != n) {
                puts("MP3: not enough RAM for the decoded samples");
                break;
            }
            *frames += (size_t)samples;
        }
        used -= info.frame_bytes;
        memmove(work->input, work->input + info.frame_bytes, used);
    }
    free(work);
    if (ok) {
        printf("MP3 decoded ahead of playback (%u ms)\n", (unsigned)((esp_timer_get_time() - began) / 1000));
        ok = audio_pcm_start(rate);
        for (size_t i = 0, left = pcm_count; ok && left; ++i) {
            size_t count = left < PCM_CHUNK ? left : PCM_CHUNK;
            ok = audio_pcm_write(decoded[i], count / channels, channels);
            left -= count;
        }
    }
    for (size_t i = 0; i < sizeof(decoded) / sizeof(*decoded); ++i) free(decoded[i]);
    return ok;
}

typedef struct {
    media_format_t format;
    FILE *file;
    TaskHandle_t caller;
    bool ok;
} playback_t;

static void playback_task(void *arg)
{
    playback_t *playback = arg;
    media_format_t format = playback->format;
    FILE *file = playback->file;
    media_fixture_t fixture = media_fixture(format);
    source_t source = {file, fixture.data, fixture.size};
    size_t frames = 0;
    bool ok = format == MEDIA_MP3 ? decode_mp3(&source, &frames) : decode_wav(&source, &frames);
    bool drained = audio_pcm_finish(ok);
    ok = ok && drained && frames > 0;
    printf("MEDIA %s %s: %s (%u PCM frames)\n", file ? "TF" : "FLASH",
           format == MEDIA_MP3 ? "MP3" : "WAV", ok ? "OK" : "FAILED", (unsigned)frames);
    playback->ok = ok;
    xTaskNotifyGive(playback->caller);
    vTaskDelete(NULL);
}

bool media_play(media_format_t format, FILE *file)
{
    playback_t playback = {format, file, xTaskGetCurrentTaskHandle(), false};
    // The MP3 decoder's frame scratch is larger than the console task stack.
    if (xTaskCreate(playback_task, "media", 24576, &playback, 5, NULL) != pdPASS) {
        puts("MEDIA: could not allocate decoder task");
        return false;
    }
    ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
    return playback.ok;
}
