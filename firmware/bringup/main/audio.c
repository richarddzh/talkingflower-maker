#include "board.h"
#include "diagnostics.h"
#include "levels.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "driver/i2s_std.h"

enum { RATE = 16000, BLOCK = 128, DMA_COUNT = 4, MAX_OUT = 512 };
_Static_assert(RATE % BLOCK == 0 && (RATE * 2 / 5) % BLOCK == 0, "use whole DMA blocks");
typedef struct {
    i2s_chan_handle_t tx, rx;
    bool tx_on, rx_on;
} audio_bus_t;

static int32_t frame[BLOCK][2];
static int16_t recording[RATE];
static bool playable;
static levels_t baseline, saved_voice;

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

static esp_err_t start(audio_bus_t *b, bool capture, unsigned rate)
{
    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    chan.dma_desc_num = DMA_COUNT;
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

static void print_levels(const char *slot, const levels_t *s)
{
    double rms = levels_rms(s);
    printf("MIC %s: samples=%lu range=[%d,%d] AC-RMS=%.1f (%.1f dBFS) clipped=%lu\n",
           slot, (unsigned long)s->count, s->lo, s->hi, rms,
           20 * log10(fmax(0.01, rms) / 32768), (unsigned long)s->clipped);
}

void audio_measure(bool voice)
{
    playable = false;
    if (!voice) baseline = (levels_t){0};
    levels_t left = {0}, right = {0};
    printf("MIC: %s; TX silent; 0.32 s settling then 1 s recording\n",
           voice ? "SPEAK NOW" : "STAY QUIET");
    audio_bus_t b = {0};
    esp_err_t err = start(&b, true, RATE);
    // INMP441 can require 2^18 BCLK edges after startup. Discard 327680 edges.
    for (int i = 0; err == ESP_OK && i < 40; ++i) err = transfer(b.rx, true);
    for (int i = 0; err == ESP_OK && i < RATE; i += BLOCK) {
        err = transfer(b.rx, true);
        if (err != ESP_OK) break;
        for (int j = 0; j < BLOCK; ++j) {
            // INMP441 drives the high 24 bits of the left Philips slot. Keep top signed 16.
            int16_t l = (int16_t)((uint32_t)frame[j][0] >> 16);
            int16_t r = (int16_t)((uint32_t)frame[j][1] >> 16);
            levels_add(&left, l);
            levels_add(&right, r);
            if (voice) recording[i + j] = l;
        }
    }
    stop(&b);
    if (err != ESP_OK) {
        printf("MIC acquisition FAILED: %s (driver/DMA/clocks); no signal verdict\n", esp_err_to_name(err));
        return;
    }
    print_levels("left", &left);
    print_levels("right (normally undriven)", &right);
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
    saved_voice = left;
    playable = res == MIC_RESPONSE;
}

bool audio_play(bool use_recording)
{
    if (use_recording && !playable) {
        puts("PLAY: no qualified RAM recording; run 'mic quiet' then 'mic voice'");
        return false;
    }
    // 500 Hz at 16 kHz. Peak = 1/64 FS, with a 10 ms edge ramp.
    static const int16_t sine[32] = {0, 100, 196, 284, 362, 426, 473, 502,
        512, 502, 473, 426, 362, 284, 196, 100, 0, -100, -196, -284, -362, -426,
        -473, -502, -512, -502, -473, -426, -362, -284, -196, -100};
    int total = use_recording ? RATE : RATE * 2 / 5;
    int mean = use_recording ? (int)(saved_voice.sum / RATE) : 0;
    int peak = use_recording ? (int)fmax(saved_voice.hi - mean, mean - saved_voice.lo) : MAX_OUT;
    if (peak < MAX_OUT) peak = MAX_OUT;

    audio_bus_t b = {0};
    esp_err_t err = start(&b, false, RATE);
    if (err == ESP_OK) err = gpio_set_level(PIN_AMP_SD, 1);
    for (int i = 0; err == ESP_OK && i < total; i += BLOCK) {
        for (int j = 0; j < BLOCK; ++j) {
            int n = i + j;
            int v = use_recording ? ((recording[n] - mean) * MAX_OUT / peak) : sine[n % 32];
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

static audio_bus_t media_bus;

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
            // A quarter of full scale keeps headroom while being audible.
            frame[j][0] = (int32_t)pcm[j * channels] * 16384;
            frame[j][1] = (int32_t)pcm[j * channels + channels - 1] * 16384;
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
