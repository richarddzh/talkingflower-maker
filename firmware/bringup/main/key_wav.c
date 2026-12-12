#include "key_wav.h"
#include "board.h"
#include "levels.h"
#include "mic_pcm.h"

#include <fcntl.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "driver/usb_serial_jtag.h"
#include "esp_crc.h"

enum { EDGE_BLOCKS = 4, SHORT_SAMPLES = MIC_RATE * 6 / 10 };
static int16_t edge[EDGE_BLOCKS][MIC_BLOCK];
static uint8_t file_buffer[4096];

static levels_t block_levels(const int16_t *pcm)
{
    levels_t level = {0};
    for (int i = 0; i < MIC_BLOCK; ++i) levels_add(&level, pcm[i]);
    return level;
}

static bool matches_short_file(const char *path, const wav_header_t *header, uint32_t expected_crc)
{
    FILE *f = fopen(path, "rb");
    if (!f) return false;
    wav_header_t actual;
    bool ok = fread(&actual, 1, sizeof(actual), f) == sizeof(actual) &&
              !memcmp(&actual, header, sizeof(actual));
    uint32_t crc = 0;
    uint8_t bytes[512];
    for (size_t left = header->data_bytes; ok && left;) {
        size_t n = left < sizeof(bytes) ? left : sizeof(bytes);
        ok = fread(bytes, 1, n, f) == n;
        if (ok) crc = esp_crc32_le(crc, bytes, n);
        left -= n;
    }
    ok = ok && crc == expected_crc && fgetc(f) == EOF && !ferror(f);
    return fclose(f) == 0 && ok;
}

static key_wav_result_t record_held(const char *path, double threshold, unsigned timed_ms)
{
    int fd = open(path, O_WRONLY | O_CREAT | O_EXCL, 0600);
    if (fd < 0) { perror("KEY WAV exclusive create"); return KEY_WAV_ERROR; }
    wav_header_t header = mic_wav_header(0);
    bool ok = write(fd, &header, sizeof(header)) == sizeof(header);
    size_t buffered = 0;
    _Static_assert(sizeof(file_buffer) % sizeof(edge[0]) == 0, "flush complete PCM blocks");
    printf("KEY WAV PRESS: %s\n", path);
    if (ok && timed_ms >= 1000) ok = mic_bench_stimulus();
    uint32_t samples = 0, crc = 0;
    unsigned consecutive = 0;
    bool sound = false;
    double peak_rms = 0;
    int lo = INT16_MAX, hi = INT16_MIN;
    // The four debounce blocks already contain the start of the press.
    unsigned ready = EDGE_BLOCKS, released = 0;
    while (ok) {
        for (unsigned i = 0; ok && i < ready; ++i) {
            if (samples > (UINT32_MAX - 44) / 2 - MIC_BLOCK) {
                puts("KEY WAV: WAV size limit reached"); ok = false; break;
            }
            levels_t block = block_levels(edge[i]);
            double rms = levels_rms(&block);
            if (block.lo < lo) lo = block.lo;
            if (block.hi > hi) hi = block.hi;
            peak_rms = fmax(peak_rms, rms);
            if (!sound) {
                consecutive = rms >= threshold ? consecutive + 1 : 0;
                sound = consecutive >= 3;
            }
            if (samples < SHORT_SAMPLES) crc = esp_crc32_le(crc, (const uint8_t *)edge[i], sizeof(edge[i]));
            memcpy(file_buffer + buffered, edge[i], sizeof(edge[i]));
            buffered += sizeof(edge[i]);
            if (buffered == sizeof(file_buffer)) {
                ok = write(fd, file_buffer, buffered) == (ssize_t)buffered;
                buffered = 0;
            }
            samples += MIC_BLOCK;
        }
        if (!ok) break;
        if (!mic_stream_read(edge[released])) { ok = false; break; }
        if (timed_ms ? samples >= timed_ms * (MIC_RATE / 1000) : gpio_get_level(PIN_KEY)) {
            if (++released == EDGE_BLOCKS) break;
            ready = 0;
        } else {
            ready = released + 1; // A bouncing release is still part of the recording.
            released = 0;
        }
    }
    header = mic_wav_header(samples);
    if (ok && buffered) ok = write(fd, file_buffer, buffered) == (ssize_t)buffered;
    if (ok) ok = lseek(fd, 0, SEEK_SET) == 0 && write(fd, &header, sizeof(header)) == sizeof(header) &&
                 fsync(fd) == 0;
    if (close(fd) != 0) ok = false;
    if (!ok) {
        printf("KEY WAV capture/write FAILED; inspect %s; no deletion or replay\n", path);
        return KEY_WAV_ERROR;
    }
    printf("KEY WAV RELEASE: %lu ms, %lu samples, peak block RMS=%.1f, sound=%s\n",
           (unsigned long)(samples / (MIC_RATE / 1000)), (unsigned long)samples,
           peak_rms, sound ? "yes" : "no");
    if (samples < SHORT_SAMPLES && !sound) {
        if (!matches_short_file(path, &header, crc) || unlink(path) != 0) {
            printf("KEY WAV verification/removal FAILED; inspect %s\n", path);
            return KEY_WAV_ERROR;
        }
        printf("KEY WAV deleted short quiet file: %s; no playback\n", path);
        return KEY_WAV_DROP;
    }
    printf("KEY WAV saved: %s (%lu bytes); PCM range=[%d,%d], capture gain=%dx\n",
           path, (unsigned long)header.data_bytes + sizeof(header), lo, hi, MIC_PCM_GAIN);
    return KEY_WAV_KEEP;
}

static key_wav_result_t wait_for_key(const char *path, unsigned timed_ms)
{
    double noise = 0;
    unsigned high = 0;
    for (unsigned i = 0; i < 72; ++i) {
        if (!mic_stream_read(edge[0])) return KEY_WAV_ERROR;
        if (i >= 40) {
            levels_t block = block_levels(edge[0]);
            noise += levels_rms(&block) / 32;
        }
        high = gpio_get_level(PIN_KEY) ? high + 1 : 0;
    }
    double threshold = fmax(128 * MIC_PCM_GAIN, fmin(512 * MIC_PCM_GAIN, 2.5 * noise));
    printf("KEY WAV READY: hold GPIO0 to record, release to replay; idle 'q' exits; threshold=%.1f\n",
           threshold);
    unsigned low = 0;
    bool armed = timed_ms || high >= EDGE_BLOCKS;
    if (timed_ms) printf("KEY WAV SELFTEST: simulated %u ms key; real mic and card; GPIO untouched\n", timed_ms);
    for (;;) {
        char c;
        if (usb_serial_jtag_read_bytes(&c, 1, 0) == 1 && (c == 'q' || c == 'Q')) return KEY_WAV_EXIT;
        if (!mic_stream_read(edge[low])) return KEY_WAV_ERROR;
        if (!timed_ms && gpio_get_level(PIN_KEY)) {
            low = 0;
            if (!armed && ++high >= EDGE_BLOCKS) armed = true;
        } else {
            high = 0;
            if (armed && ++low == EDGE_BLOCKS) return record_held(path, threshold, timed_ms);
        }
    }
}

key_wav_result_t key_wav_take(const char *path, unsigned timed_ms)
{
    key_wav_result_t result = mic_stream_start() ? wait_for_key(path, timed_ms) : KEY_WAV_ERROR;
    mic_stream_stop();
    return result;
}
