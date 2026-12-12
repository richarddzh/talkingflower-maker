#include "board.h"
#include "diagnostics.h"
#include "key_wav.h"
#include "mic_pcm.h"
#include "levels.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "driver/i2s_std.h"
#include "esp_attr.h"

enum { RATE = MIC_RATE, BLOCK = MIC_BLOCK, DMA_COUNT = 4, MAX_OUT = 512 };
_Static_assert(RATE % BLOCK == 0 && (RATE * 2 / 5) % BLOCK == 0, "use whole DMA blocks");
typedef struct {
    i2s_chan_handle_t tx, rx;
    bool tx_on, rx_on;
} audio_bus_t;

static int32_t frame[BLOCK][2];
// ESP32-C3 is little-endian; expose one contiguous PCM WAV without a second audio buffer.
static struct {
    wav_header_t header;
    int16_t pcm[RATE];
} recording;
_Static_assert(sizeof(wav_header_t) == 44 && sizeof(recording) == 44 + 2 * RATE, "PCM WAV layout");
static bool playable;
static levels_t baseline, saved_pcm;
static const int16_t sine[32] = {0, 100, 196, 284, 362, 426, 473, 502,
    512, 502, 473, 426, 362, 284, 196, 100, 0, -100, -196, -284, -362, -426,
    -473, -502, -512, -502, -473, -426, -362, -284, -196, -100};

void audio_set_gain(bool high_gain)
{
    const gpio_config_t gain = {
        .pin_bit_mask = 1ULL << PIN_AMP_GAIN,
        .mode = high_gain ? GPIO_MODE_OUTPUT_OD : GPIO_MODE_INPUT,
    };
    ESP_ERROR_CHECK(gpio_set_level(PIN_AMP_GAIN, 0));
    ESP_ERROR_CHECK(gpio_config(&gain));
}

void audio_idle(void)
{
    const gpio_config_t cfg = {
        .mode = GPIO_MODE_OUTPUT,
        .pin_bit_mask = (1ULL << PIN_AMP_DIN) | (1ULL << PIN_BCLK) | (1ULL << PIN_WS) | (1ULL << PIN_AMP_SD),
    };
    ESP_ERROR_CHECK(gpio_set_level(PIN_AMP_SD, 0));
    ESP_ERROR_CHECK(gpio_set_level(PIN_AMP_DIN, 0));
    ESP_ERROR_CHECK(gpio_set_level(PIN_BCLK, 0));
    ESP_ERROR_CHECK(gpio_set_level(PIN_WS, 0));
    ESP_ERROR_CHECK(gpio_config(&cfg));
}

static void stop(audio_bus_t *b)
{
    ESP_ERROR_CHECK(gpio_set_level(PIN_AMP_SD, 0));
    if (b->rx_on) ESP_ERROR_CHECK(i2s_channel_disable(b->rx));
    if (b->tx_on) ESP_ERROR_CHECK(i2s_channel_disable(b->tx));
    if (b->rx) ESP_ERROR_CHECK(i2s_del_channel(b->rx));
    if (b->tx) ESP_ERROR_CHECK(i2s_del_channel(b->tx));
    audio_idle();
}

static audio_bus_t key_mic;
static mic_pcm_t key_filter;
static bool bench_sound;
static unsigned bench_block;
static volatile bool mic_overflow;

static bool IRAM_ATTR rx_overflow(i2s_chan_handle_t chan, i2s_event_data_t *event, void *ctx)
{
    mic_overflow = true;
    return false;
}

static esp_err_t start(audio_bus_t *b, bool capture, unsigned rate)
{
    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    chan.dma_desc_num = b == &key_mic ? 24 : DMA_COUNT;
    chan.dma_frame_num = BLOCK;
    chan.auto_clear = true; // Underrun must produce silence, never repeat previous audio.
    i2s_std_config_t std = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(rate),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_STEREO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED, .bclk = PIN_BCLK, .ws = PIN_WS,
            .dout = PIN_AMP_DIN, .din = capture ? PIN_MIC_SD : I2S_GPIO_UNUSED,
        },
    };
    esp_err_t err = i2s_new_channel(&chan, &b->tx, capture ? &b->rx : NULL);
    if (err == ESP_OK) err = i2s_channel_init_std_mode(b->tx, &std);
    if (err == ESP_OK && capture) err = i2s_channel_init_std_mode(b->rx, &std);
    if (err == ESP_OK && b == &key_mic) {
        const i2s_event_callbacks_t callbacks = {.on_recv_q_ovf = rx_overflow};
        err = i2s_channel_register_event_callback(b->rx, &callbacks, NULL);
    }
    if (err == ESP_OK && capture) err = gpio_set_pull_mode(PIN_MIC_SD, GPIO_PULLDOWN_ONLY);
    if (err == ESP_OK && capture) {
        err = i2s_channel_enable(b->rx);
        b->rx_on = err == ESP_OK;
    }
    if (err == ESP_OK) {
        err = i2s_channel_enable(b->tx); // TX drives both clocks; fresh DMA is zero-filled.
        b->tx_on = err == ESP_OK;
    }
    return err;
}

static esp_err_t transfer(i2s_chan_handle_t ch, bool read)
{
    size_t bytes = 0;
    esp_err_t err = read ? i2s_channel_read(ch, frame, sizeof(frame), &bytes, 250)
                         : i2s_channel_write(ch, frame, sizeof(frame), &bytes, 250);
    return err != ESP_OK ? err : bytes == sizeof(frame) ? ESP_OK : ESP_ERR_INVALID_SIZE;
}

bool mic_stream_start(void)
{
    mic_overflow = false;
    key_filter = (mic_pcm_t){0};
    bench_sound = false;
    esp_err_t err = start(&key_mic, true, RATE);
    if (err != ESP_OK) printf("KEY WAV I2S start FAILED: %s\n", esp_err_to_name(err));
    return err == ESP_OK;
}

bool mic_stream_read(int16_t pcm[MIC_BLOCK])
{
    esp_err_t err = ESP_OK;
    if (bench_sound) {
        // A fixed alternating pitch, never the received mic data.
        unsigned harmonic = 1 + ((bench_block++ / 12) % 3);
        for (int j = 0; j < BLOCK; ++j)
            frame[j][0] = frame[j][1] = sine[(j * harmonic) % 32] * (8 * 65536);
        err = transfer(key_mic.tx, false);
    }
    if (err == ESP_OK) err = transfer(key_mic.rx, true);
    if (err != ESP_OK || mic_overflow) {
        printf("KEY WAV I2S read FAILED: %s; overrun=%d\n", esp_err_to_name(err), mic_overflow);
        return false;
    }
    for (int i = 0; i < BLOCK; ++i) pcm[i] = mic_pcm_sample(&key_filter, frame[i][0]);
    return true;
}

bool mic_bench_stimulus(void)
{
    esp_err_t err = gpio_set_level(PIN_AMP_SD, 1);
    if (err != ESP_OK) { printf("Bench amp enable FAILED: %s\n", esp_err_to_name(err)); return false; }
    bench_block = 0;
    bench_sound = true;
    puts("KEY WAV SELFTEST: fixed 500/1000/1500 Hz speaker stimulus; recording only real mic input");
    return true;
}

void mic_stream_stop(void)
{
    stop(&key_mic);
    key_mic = (audio_bus_t){0};
}

static void print_levels(const char *slot, const levels_t *s)
{
    double rms = levels_rms(s);
    printf("MIC %s: samples=%lu range=[%d,%d] AC-RMS=%.1f (%.1f dBFS) clipped=%lu\n",
           slot, (unsigned long)s->count, s->lo, s->hi, rms,
           20 * log10(fmax(0.01, rms) / 32768), (unsigned long)s->clipped);
}

static bool capture(int16_t *pcm, levels_t *left, levels_t *right)
{
    playable = false;
    mic_pcm_t filter = {0};
    saved_pcm = (levels_t){0};
    printf("MIC: %s; TX silent; 0.32 s settling then 1 s recording\n",
           pcm ? "RECORDING NOW" : "STAY QUIET");
    audio_bus_t b = {0};
    esp_err_t err = start(&b, true, RATE);
    // INMP441 can require 2^18 BCLK edges after startup. Discard 327680 edges.
    for (int i = 0; err == ESP_OK && i < 40; ++i) {
        err = transfer(b.rx, true);
        if (pcm && err == ESP_OK)
            for (int j = 0; j < BLOCK; ++j) mic_pcm_sample(&filter, frame[j][0]);
    }
    for (int i = 0; err == ESP_OK && i < RATE; i += BLOCK) {
        err = transfer(b.rx, true);
        if (err != ESP_OK) break;
        for (int j = 0; j < BLOCK; ++j) {
            // INMP441 drives the high 24 bits of the left Philips slot. Keep top signed 16.
            int16_t l = (int16_t)((uint32_t)frame[j][0] >> 16);
            int16_t r = (int16_t)((uint32_t)frame[j][1] >> 16);
            levels_add(left, l);
            levels_add(right, r);
            if (pcm) {
                pcm[i + j] = mic_pcm_sample(&filter, frame[j][0]);
                levels_add(&saved_pcm, pcm[i + j]);
            }
        }
    }
    stop(&b);
    if (err != ESP_OK) {
        printf("MIC acquisition FAILED: %s (driver/DMA/clocks); no signal verdict\n", esp_err_to_name(err));
        return false;
    }
    print_levels("left", left);
    print_levels("right (normally undriven)", right);
    if (pcm) print_levels("compensated PCM16", &saved_pcm);
    return true;
}

bool audio_record_wav(media_fixture_t *wav)
{
    levels_t left = {0}, right = {0};
    if (!capture(recording.pcm, &left, &right)) return false;
    if (left.hi - left.lo <= 1) puts("MIC SUSPECT: flat left slot; file is not proof of acoustic input");
    if (left.clipped) puts("MIC SUSPECT: clipped left slot");
    recording.header = mic_wav_header(RATE);
    *wav = (media_fixture_t){(const uint8_t *)&recording, sizeof(recording)};
    return true;
}

void audio_measure(bool voice)
{
    if (!voice) baseline = (levels_t){0};
    levels_t left = {0}, right = {0};
    if (!capture(voice ? recording.pcm : NULL, &left, &right)) return;
    if (!voice) {
        baseline = left;
        puts("MIC: quiet reference stored. Run 'mic voice' while speaking.");
        return;
    }
    static const char *const result[] = {
        [MIC_RESPONSE] = "RESPONSE: left rises above reference; confirm speech with 'play'",
        [MIC_NO_BASELINE] = "INCONCLUSIVE: run 'mic quiet' first",
        [MIC_FLAT] = "INCONCLUSIVE: flat/near-stuck data; silence, open wire or absent module clocks",
        [MIC_CLIPPED] = "SUSPECT: clipping/rail samples; move back, check data and supply",
        [MIC_WRONG_SLOT] = "SUSPECT: inactive right slot carries AC; check L/R, floating SD, clocks",
        [MIC_HIGH_NOISE] = "SUSPECT: high quiet noise or DC; inspect environment, ground, SD",
        [MIC_WEAK_RESPONSE] = "INCONCLUSIVE: weak/no rise above quiet; repeat closer or check wiring",
    };
    mic_result_t res = levels_compare(&baseline, &left, &right);
    puts(result[res]);
    playable = res == MIC_RESPONSE;
}

bool audio_play(bool use_recording)
{
    if (use_recording && !playable) {
        puts("PLAY: no qualified RAM recording; run 'mic quiet' then 'mic voice'");
        return false;
    }
    // 500 Hz at 16 kHz. Peak = 1/64 FS, with a 10 ms edge ramp.
    int total = use_recording ? RATE : RATE * 2 / 5;
    int mean = use_recording ? (int)(saved_pcm.sum / RATE) : 0;
    int peak = use_recording ? (int)fmax(saved_pcm.hi - mean, mean - saved_pcm.lo) : MAX_OUT;
    if (peak < MAX_OUT) peak = MAX_OUT;

    audio_bus_t b = {0};
    esp_err_t err = start(&b, false, RATE);
    if (err == ESP_OK) err = gpio_set_level(PIN_AMP_SD, 1);
    for (int i = 0; err == ESP_OK && i < total; i += BLOCK) {
        for (int j = 0; j < BLOCK; ++j) {
            int n = i + j;
            int v = use_recording ? ((recording.pcm[n] - mean) * MAX_OUT / peak) : sine[n % 32];
            int ramp = n < total - 1 - n ? n : total - 1 - n;
            if (ramp < RATE / 100) v = v * ramp / (RATE / 100);
            frame[j][0] = frame[j][1] = v * 65536;
        }
        err = transfer(b.tx, false);
    }
    memset(frame, 0, sizeof(frame));
    for (int i = 0; err == ESP_OK && i <= DMA_COUNT; ++i) err = transfer(b.tx, false);
    stop(&b);
    if (err != ESP_OK) printf("AUDIO TX FAILED: %s\n", esp_err_to_name(err));
    else printf("TX sent. Did you hear %s? Type 'heard' or 'notheard'.\n",
                use_recording ? "your words" : "the short tone");
    return err == ESP_OK;
}

void audio_check_tones(void)
{
    enum { SETTLE = 48, MEASURE = 48 };
    double amplitude[3][2] = {0};
    bool clipped = false;
    audio_bus_t bus = {0};
    esp_err_t err = start(&bus, true, RATE);
    for (int phase = 0; err == ESP_OK && phase < 3; ++phase) {
        err = gpio_set_level(PIN_AMP_SD, phase != 0);
        for (int block = 0; err == ESP_OK && block < SETTLE + MEASURE; ++block) {
            // Fixed stimulus (peak 1/16 FS); never feed the microphone back into TX.
            for (int j = 0; j < BLOCK; ++j)
                frame[j][0] = frame[j][1] = sine[(j * phase) % 32] * (4 * 65536);
            err = transfer(bus.tx, false);
            if (err == ESP_OK) err = transfer(bus.rx, true);
            if (err != ESP_OK || block < SETTLE) continue;
            for (int bin = 1; bin <= 2; ++bin) {
                int64_t real = 0, imag = 0;
                for (int j = 0; j < BLOCK; ++j) {
                    int16_t v = (int16_t)((uint32_t)frame[j][0] >> 16);
                    if (v >= 32440 || v <= -32440) clipped = true;
                    real += v * sine[(j * bin + 8) % 32];
                    imag += v * sine[(j * bin) % 32];
                }
                amplitude[phase][bin - 1] += hypot((double)real, (double)imag)
                                             * 2 / (BLOCK * 512 * MEASURE);
            }
        }
    }
    stop(&bus);
    if (err != ESP_OK) {
        printf("MIC TONES acquisition FAILED: %s\n", esp_err_to_name(err));
        return;
    }
    for (int i = 0; i < 3; ++i)
        printf("MIC TONES output=%d Hz: left 500 Hz=%.1f, 1000 Hz=%.1f (peak PCM counts)\n",
               i * 500, amplitude[i][0], amplitude[i][1]);
    bool response = !clipped;
    for (int i = 0; i < 2; ++i) {
        double other = fmax(amplitude[0][i], amplitude[2 - i][i]);
        if (amplitude[i + 1][i] < fmax(16, 3 * other)) response = false;
    }
    printf("MIC TONES: %s; clipping=%s\n", response ? "both frequencies tracked" : "INCONCLUSIVE",
           clipped ? "yes" : "no");
}

static audio_bus_t media_bus;

static int32_t playback_slot(int16_t pcm)
{
    return (int32_t)pcm * 16384; // All WAV playback paths use the same quarter-scale ceiling.
}

enum { DECIMATE = 4, TAIL = 12 * BLOCK };
typedef struct { double correlation, matched_rms; } listen_result_t;

// Average four samples and take a first difference: compare waveform, not room DC or hum.
static int16_t feature(int sum, int *previous)
{
    int next = sum / DECIMATE, delta = (next - *previous) / 2;
    *previous = next;
    return delta;
}

static listen_result_t compare_echo(const int16_t *ref, const int16_t *mic, size_t count)
{
    uint64_t xx = 0, yy = 0;
    for (size_t i = 0; i < count; ++i) {
        xx += ref[i] * ref[i];
        yy += mic[i] * mic[i];
    }
    listen_result_t best = {0};
    for (size_t lag = 0; xx && lag <= TAIL / DECIMATE; ++lag) {
        int64_t xy = 0;
        for (size_t i = 0; i < count; ++i) xy += ref[i] * mic[i + lag];
        double corr = yy ? fabs((double)xy) / sqrt((double)xx * yy) : 0;
        if (corr > best.correlation)
            best = (listen_result_t){corr, fabs((double)xy) / sqrt((double)xx * count)};
        if (lag < TAIL / DECIMATE) {
            yy -= mic[lag] * mic[lag];
            yy += mic[count + lag] * mic[count + lag];
        }
    }
    return best;
}

static bool listen_pass(const int16_t *pcm, size_t n, int16_t *mic, bool amp)
{
    audio_bus_t b = {0};
    esp_err_t err = start(&b, true, RATE);
    int prev = 0;
    for (int base = -40 * BLOCK; err == ESP_OK && base < (int)n + TAIL; base += BLOCK) {
        if (base == 0) err = gpio_set_level(PIN_AMP_SD, amp);
        for (int j = 0; j < BLOCK; ++j) {
            int i = base + j;
            frame[j][0] = frame[j][1] = i >= 0 && i < (int)n ? playback_slot(pcm[i]) : 0;
        }
        if (err == ESP_OK) err = transfer(b.tx, false);
        if (err == ESP_OK) err = transfer(b.rx, true);
        if (err != ESP_OK || base < 0) continue;
        for (int j = 0; j < BLOCK; j += DECIMATE) {
            int sum = 0;
            for (int k = 0; k < DECIMATE; ++k) sum += frame[j + k][0] >> 16;
            mic[(base + j) / DECIMATE] = feature(sum, &prev);
        }
    }
    stop(&b);
    if (err != ESP_OK) printf("LISTEN I2S FAILED: %s\n", esp_err_to_name(err));
    return err == ESP_OK;
}

bool audio_listen_wav(FILE *file)
{
    wav_header_t header;
    if (fread(&header, 1, sizeof(header), file) != sizeof(header)) {
        puts("LISTEN: incomplete WAV header"); return false;
    }
    uint32_t samples = header.data_bytes / 2;
    wav_header_t expected = mic_wav_header(samples);
    if (memcmp(&header, &expected, sizeof(header)) || samples < RATE / 5) {
        puts("LISTEN: needs a recorder WAV (16 kHz mono PCM16, at least 0.2 s)"); return false;
    }
    size_t n = (samples < RATE ? samples : RATE) / BLOCK * BLOCK;
    int16_t *work = malloc((n + n / DECIMATE + (n + TAIL) / DECIMATE) * sizeof(*work));
    if (!work) { puts("LISTEN: not enough RAM for the diagnostic excerpt"); return false; }
    int16_t *ref = work + n, *mic = ref + n / DECIMATE;
    bool ok = fread(work, sizeof(*work), n, file) == n;
    if (!ok) puts("LISTEN: truncated WAV payload");
    int prev = 0;
    for (size_t i = 0; ok && i < n; i += DECIMATE) {
        int sum = 0;
        for (int k = 0; k < DECIMATE; ++k) sum += work[i + k];
        ref[i / DECIMATE] = feature(sum, &prev);
    }
    listen_result_t passes[2] = {0};
    for (int amp = 0; ok && amp < 2; ++amp) {
        ok = listen_pass(work, n, mic, amp);
        if (!ok) break;
        passes[amp] = compare_echo(ref, mic, n / DECIMATE);
        printf("LISTEN %s: %u file frames; correlation=%.3f matched_rms=%.2f\n", amp ? "speaker" : "muted",
               (unsigned)n, passes[amp].correlation, passes[amp].matched_rms);
    }
    free(work);
    if (!ok) return false;
    bool detected = passes[1].correlation >= .20 && passes[1].correlation >= passes[0].correlation + .10 &&
                    passes[1].matched_rms >= fmax(1.0, 3 * passes[0].matched_rms);
    puts(detected ? "LISTEN: acoustic match" : "LISTEN: INCONCLUSIVE; no clear acoustic match");
    return detected;
}

bool audio_pcm_start(unsigned rate)
{
    if (rate < 8000 || rate > 48000 || media_bus.tx) return false;
    esp_err_t err = start(&media_bus, false, rate);
    if (err == ESP_OK) err = gpio_set_level(PIN_AMP_SD, 1);
    if (err != ESP_OK) printf("MEDIA I2S start: %s\n", esp_err_to_name(err));
    return err == ESP_OK;
}

bool audio_pcm_write(const int16_t *pcm, size_t frames, unsigned channels)
{
    while (frames) {
        size_t n = frames < BLOCK ? frames : BLOCK;
        for (size_t j = 0; j < n; ++j) {
            frame[j][0] = playback_slot(pcm[j * channels]);
            frame[j][1] = playback_slot(pcm[j * channels + channels - 1]);
        }
        size_t bytes = 0, expected = n * sizeof(frame[0]);
        esp_err_t err = i2s_channel_write(media_bus.tx, frame, expected, &bytes, 250);
        if (err != ESP_OK || bytes != expected) {
            printf("MEDIA I2S write: %s (%u/%u bytes)\n", esp_err_to_name(err), (unsigned)bytes, (unsigned)expected);
            return false;
        }
        pcm += n * channels;
        frames -= n;
    }
    return true;
}

bool audio_pcm_finish(bool drain)
{
    bool ok = true;
    if (drain && media_bus.tx_on) {
        memset(frame, 0, sizeof(frame));
        for (int i = 0; ok && i <= DMA_COUNT; ++i) ok = transfer(media_bus.tx, false) == ESP_OK;
    }
    stop(&media_bus);
    media_bus = (audio_bus_t){0};
    return ok;
}
