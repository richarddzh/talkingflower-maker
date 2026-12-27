#include "clock_media.h"
#include "clock_music.h"

#include <errno.h>
#include <dirent.h>
#include <strings.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "board.h"
#include "key_wav.h"
#include "mic_pcm.h"
#include "driver/i2s_std.h"
#include "driver/sdspi_host.h"
#include "esp_attr.h"
#include "esp_audio_simple_dec.h"
#include "esp_mp3_dec.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "esp_vfs_fat.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "sdmmc_cmd.h"

#define MOUNT "/tf"
#define TMP MOUNT "/TMP"
enum {
    DEBOUNCE_US = 30000, HOLD_US = 650000, LIMIT_US = CLOCK_RECORD_SECONDS * 1000000,
    SETTLE_BLOCKS = 40, DMA_BLOCKS = 6, RX_DMA_BLOCKS = 12, QUEUE_BLOCKS = 128,
    MAX_BLOCKS = CLOCK_RECORD_SECONDS * MIC_RATE / MIC_BLOCK,
};

static sdmmc_card_t *card;
static bool spi_owned;

static esp_err_t first_error(esp_err_t first, esp_err_t next)
{
    return first == ESP_OK ? next : first;
}

static esp_err_t deselect(void)
{
    esp_err_t err = gpio_set_level(PIN_TF_CS, 1);
    const gpio_config_t cs = {
        .pin_bit_mask = 1ULL << PIN_TF_CS, .mode = GPIO_MODE_OUTPUT, .pull_up_en = GPIO_PULLUP_ENABLE,
    };
    return first_error(err, gpio_config(&cs));
}

esp_err_t clock_card_unmount(void)
{
    esp_err_t err = ESP_OK;
    if (card) {
        // All callers close/sync their files first. The SDSPI driver polls card busy on writes.
        err = sdmmc_get_status(card);
        err = first_error(err, esp_vfs_fat_sdcard_unmount(MOUNT, card));
        card = NULL;
    }
    if (spi_owned) {
        esp_err_t freed = spi_bus_free(SDSPI_DEFAULT_HOST);
        spi_owned = freed != ESP_OK;
        err = first_error(err, freed);
    }
    return first_error(err, deselect());
}

esp_err_t clock_card_mount(void)
{
    if (card) return ESP_OK;
    if (spi_owned) return ESP_ERR_INVALID_STATE;
    const spi_bus_config_t bus = {
        .mosi_io_num = PIN_TF_MOSI, .miso_io_num = PIN_TF_MISO, .sclk_io_num = PIN_TF_CLK,
        .quadwp_io_num = -1, .quadhd_io_num = -1, .max_transfer_sz = 4096,
    };
    sdmmc_host_t host = SDSPI_HOST_DEFAULT();
    host.max_freq_khz = 4000;
    sdspi_device_config_t dev = SDSPI_DEVICE_CONFIG_DEFAULT();
    dev.host_id = host.slot;
    dev.gpio_cs = PIN_TF_CS;
    const esp_vfs_fat_sdmmc_mount_config_t opts = {
        .format_if_mount_failed = false, .max_files = 5, .disk_status_check_enable = true,
    };
    esp_err_t err = deselect();
    if (err == ESP_OK) err = spi_bus_initialize(dev.host_id, &bus, SPI_DMA_CH_AUTO);
    if (err != ESP_OK) return err;
    spi_owned = true;
    err = gpio_set_pull_mode(PIN_TF_MISO, GPIO_PULLUP_ONLY);
    if (err == ESP_OK) {
        sdmmc_card_t *mounted = NULL;
        vTaskDelay(1);
        err = esp_vfs_fat_sdspi_mount(MOUNT, &host, &dev, &opts, &mounted);
        if (err == ESP_OK) card = mounted;
    }
    if (err != ESP_OK) clock_card_unmount();
    return err;
}

static esp_err_t idle_pins(void)
{
    const gpio_config_t outputs = {
        .pin_bit_mask = (1ULL << PIN_AMP_SD) | (1ULL << PIN_AMP_DIN) | (1ULL << PIN_WS) | (1ULL << PIN_BCLK),
        .mode = GPIO_MODE_OUTPUT,
    };
    const gpio_config_t inputs = {
        .pin_bit_mask = (1ULL << PIN_MIC_SD) | (1ULL << PIN_AMP_GAIN), .mode = GPIO_MODE_INPUT,
    };
    esp_err_t err = gpio_set_level(PIN_AMP_SD, 0);
    err = first_error(err, gpio_set_level(PIN_AMP_DIN, 0));
    err = first_error(err, gpio_set_level(PIN_WS, 0));
    err = first_error(err, gpio_set_level(PIN_BCLK, 0));
    err = first_error(err, gpio_config(&outputs));
    return first_error(err, gpio_config(&inputs));
}

void clock_audio_idle(void)
{
    idle_pins();
    if (!spi_owned) deselect();
}

typedef struct {
    i2s_chan_handle_t chan;
    bool enabled;
    volatile bool overflow;
} audio_t;

static bool IRAM_ATTR rx_overflow(i2s_chan_handle_t chan, i2s_event_data_t *event, void *ctx)
{
    ((audio_t *)ctx)->overflow = true;
    return false;
}

static esp_err_t audio_start(audio_t *bus, bool capture, unsigned rate)
{
    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    chan.dma_desc_num = capture ? RX_DMA_BLOCKS : DMA_BLOCKS;
    chan.dma_frame_num = MIC_BLOCK;
    chan.auto_clear = true;
    const i2s_std_config_t std = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(rate),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_STEREO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED, .bclk = PIN_BCLK, .ws = PIN_WS,
            .dout = capture ? I2S_GPIO_UNUSED : PIN_AMP_DIN, .din = capture ? PIN_MIC_SD : I2S_GPIO_UNUSED,
        },
    };
    esp_err_t err = idle_pins();
    if (err == ESP_OK) err = i2s_new_channel(&chan, capture ? NULL : &bus->chan, capture ? &bus->chan : NULL);
    if (err == ESP_OK) err = i2s_channel_init_std_mode(bus->chan, &std);
    if (err == ESP_OK && capture) {
        const i2s_event_callbacks_t callbacks = {.on_recv_q_ovf = rx_overflow};
        err = i2s_channel_register_event_callback(bus->chan, &callbacks, bus);
        if (err == ESP_OK) err = gpio_set_pull_mode(PIN_MIC_SD, GPIO_PULLDOWN_ONLY);
    }
    if (err == ESP_OK) {
        err = i2s_channel_enable(bus->chan);
        bus->enabled = err == ESP_OK;
    }
    return err;
}

static esp_err_t audio_stop(audio_t *bus)
{
    esp_err_t err = gpio_set_level(PIN_AMP_SD, 0);
    if (bus->enabled) err = first_error(err, i2s_channel_disable(bus->chan));
    if (bus->chan) err = first_error(err, i2s_del_channel(bus->chan));
    return first_error(err, idle_pins());
}

static esp_err_t transfer(audio_t *bus, bool capture, void *slots, size_t length)
{
    size_t bytes = 0;
    esp_err_t err = capture ? i2s_channel_read(bus->chan, slots, length, &bytes, 200)
                            : i2s_channel_write(bus->chan, slots, length, &bytes, 200);
    if (err != ESP_OK) return err;
    return bytes == length && !bus->overflow ? ESP_OK : ESP_ERR_INVALID_RESPONSE;
}

typedef struct {
    FILE *file;
    unsigned rate, channels;
    bool music;
    const uint8_t *buffer;
    size_t length, pos;
} source_t;

esp_err_t clock_detect_mic(bool *present)
{
    if (!present) return ESP_ERR_INVALID_ARG;
    *present = false;
    audio_t bus = {0};
    esp_err_t err = audio_start(&bus, true, MIC_RATE);
    int32_t slots[MIC_BLOCK][2];
    // The INMP441 drives the left slot and releases SD in the right slot.
    // Check both bias directions: silence is not evidence that the mic is absent.
    bool driven[2] = {false, false};
    for (unsigned bias = 0; bias < 2 && err == ESP_OK; ++bias) {
        err = gpio_set_pull_mode(PIN_MIC_SD, bias ? GPIO_PULLUP_ONLY : GPIO_PULLDOWN_ONLY);
        unsigned matched = 0;
        unsigned discard = bias ? RX_DMA_BLOCKS + 1 : SETTLE_BLOCKS;
        for (unsigned b = 0; err == ESP_OK && b < discard + 4; ++b) {
            err = transfer(&bus, true, slots, sizeof(slots));
            if (err != ESP_OK || b < discard) continue;
            for (unsigned i = 0; i < MIC_BLOCK; ++i) {
                uint32_t idle = bias ? 0xffff : 0;
                uint32_t left = (uint32_t)slots[i][0] >> 16;
                uint32_t right = (uint32_t)slots[i][1] >> 16;
                if (right == idle && left != idle) ++matched;
            }
        }
        driven[bias] = matched >= MIC_BLOCK;
    }
    err = first_error(err, audio_stop(&bus));
    if (err == ESP_OK) *present = driven[0] || driven[1];
    return err;
}

esp_err_t clock_key_gesture(bool already_pressed, bool *held, time_t *released, bool setup_menu,
                            bool *over_two_seconds)
{
    *held = false;
    int64_t start = esp_timer_get_time(), down = already_pressed ? start : -1, up = -1;
#ifdef FLOWER_USB_MENU_KEYS
    if (setup_menu) ESP_LOGI("voice_clock", "USB menu ready: n=next h=confirm");
#endif
    for (;;) {
#ifdef FLOWER_USB_MENU_KEYS
        if (setup_menu && down < 0 && gpio_get_level(PIN_KEY)) {
            char key;
            ssize_t n = read(STDIN_FILENO, &key, 1);
            if (n == 1 && (key == 'n' || key == 'h')) {
                *held = key == 'h';
                ESP_LOGI("voice_clock", "USB menu key: %c", key);
                return ESP_OK;
            }
            if (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) return ESP_FAIL;
        }
#endif
        int64_t now = esp_timer_get_time();
        if (!gpio_get_level(PIN_KEY)) {
            if (down < 0) down = now;
            up = -1;
            if (!setup_menu && now - down >= LIMIT_US + 2000000) return ESP_ERR_TIMEOUT;
        } else if (down >= 0) {
            if (up < 0) {
                up = now;
                if (released) *released = time(NULL);
            }
            if (up - down < DEBOUNCE_US && !already_pressed) down = up = -1;
            else if (now - up >= DEBOUNCE_US) {
                *held = up - down >= HOLD_US;
                if (over_two_seconds) *over_two_seconds = up - down > 2000000;
                return ESP_OK;
            }
        }
        if (!setup_menu && down < 0 && now - start > 180000000) return ESP_ERR_TIMEOUT;
        vTaskDelay(1);
    }
}

static bool seek_to(source_t *src, size_t pos)
{
    if (pos > src->length || (src->file && fseek(src->file, (long)pos, SEEK_SET) != 0)) return false;
    src->pos = pos;
    return true;
}

static bool get_bytes(source_t *src, void *out, size_t length)
{
    if (length > src->length - src->pos) return false;
    if (src->file) {
        if (fread(out, 1, length, src->file) != length) return false;
    } else {
        memcpy(out, src->buffer + src->pos, length);
    }
    src->pos += length;
    return true;
}

static uint32_t le32(const uint8_t *p)
{
    return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static esp_err_t wav_data(source_t *src, size_t *data_size)
{
    uint8_t h[16];
    if (!get_bytes(src, h, 12) || memcmp(h, "RIFF", 4) || memcmp(h + 8, "WAVE", 4) ||
        le32(h + 4) != src->length - 8) return ESP_ERR_INVALID_RESPONSE;
    bool fmt = false;
    size_t data_pos = 0;
    for (unsigned chunks = 0; src->pos < src->length; ++chunks) {
        if (chunks == 128 || !get_bytes(src, h, 8)) return ESP_ERR_INVALID_RESPONSE;
        uint32_t size = le32(h + 4);
        size_t left = src->length - src->pos;
        if (size > left || (size & 1) > left - size) return ESP_ERR_INVALID_SIZE;
        size_t next = src->pos + size + (size & 1);
        if (!memcmp(h, "fmt ", 4)) {
            if (fmt || size < 16 || !get_bytes(src, h, 16)) return ESP_ERR_INVALID_RESPONSE;
            src->rate = le32(h+4);
            src->channels = h[2];
            if (h[0] != 1 || h[1] || h[3] || (src->channels != 1 && src->channels != 2) ||
                src->rate < 8000 || src->rate > 48000 || le32(h+8) != src->rate * src->channels * 2 ||
                h[12] != src->channels * 2 || h[13] || h[14] != 16 || h[15] ||
                (!src->music && (src->rate != MIC_RATE || src->channels != 1)))
                return ESP_ERR_NOT_SUPPORTED;
            fmt = true;
        } else if (!memcmp(h, "data", 4)) {
            if (!fmt || data_pos || !size || size % (2 * src->channels)) return ESP_ERR_INVALID_RESPONSE;
            data_pos = src->pos;
            *data_size = size;
        }
        if (next == src->length) break; // fstat/buffer length already bounded this final chunk.
        if (next != src->pos && !seek_to(src, next)) return ESP_FAIL;
    }
    if (!data_pos) return ESP_ERR_INVALID_RESPONSE;
    return seek_to(src, data_pos) ? ESP_OK : ESP_FAIL;
}

static bool key_interrupt(int64_t *down_since)
{
    if (gpio_get_level(PIN_KEY)) {
        *down_since = -1;
        return false;
    }
    int64_t now = esp_timer_get_time();
    if (*down_since < 0) *down_since = now;
    return now - *down_since >= DEBOUNCE_US;
}

// Watch SW1 while the decoder, reader and FAT handles are being closed. A
// sample taken only after fclose cannot distinguish a held stop from a new press.
enum { STOP_RELEASED = BIT0, STOP_REPRESSED = BIT1, STOP_HELD = BIT2 };
static EventGroupHandle_t stop_events;

static EventBits_t watch_stop_key(void)
{
    int64_t start = esp_timer_get_time(), up = -1;
    for (;;) {
        int64_t now = esp_timer_get_time();
        bool down = !gpio_get_level(PIN_KEY);
        if (up >= 0 && now - up >= DEBOUNCE_US) {
            if (down) return STOP_REPRESSED;
            if (now - up >= DEBOUNCE_US + 300000) return STOP_RELEASED;
        } else if (down) up = -1;
        else if (up < 0) up = now;
        if (up < 0 && now - start >= 2000000) return STOP_HELD;
        vTaskDelay(1);
    }
}

static void watch_stop_task(void *arg)
{
    EventBits_t result = watch_stop_key();
    xEventGroupSetBits(arg, result);
    vTaskDelete(NULL);
}

static void begin_music_stop(void)
{
    stop_events = xEventGroupCreate();
    if (!stop_events || xTaskCreate(watch_stop_task, "music_stop", 2048, stop_events, 4, NULL) != pdPASS) {
        if (stop_events) vEventGroupDelete(stop_events);
        stop_events = NULL;
        ESP_LOGW("clock_media", "Low memory; checking stop release after cleanup");
    }
}

static bool music_stop_repressed(void)
{
    EventBits_t result;
    if (stop_events) {
        result = xEventGroupWaitBits(stop_events, STOP_RELEASED | STOP_REPRESSED | STOP_HELD,
                                     pdFALSE, pdFALSE, portMAX_DELAY);
        vEventGroupDelete(stop_events);
        stop_events = NULL;
    } else result = watch_stop_key();
    ESP_LOGI("clock_media", "Music stop: %s", result == STOP_HELD ? "held" :
             result == STOP_REPRESSED ? "new press" : "released");
    return result == STOP_REPRESSED || (result == STOP_RELEASED && !gpio_get_level(PIN_KEY));
}

enum { READ_BYTES = 2048, READ_BLOCKS = 12, PRIMED = BIT0, STOP_READER = BIT1, READER_DONE = BIT2 };
typedef struct {
    source_t *src;
    size_t remaining;
    QueueHandle_t queue;
    EventGroupHandle_t events;
} reader_t;

static void read_ahead(void *arg)
{
    reader_t *r = arg;
    uint8_t block[READ_BYTES] = {0};
    unsigned count = 0;
    while (r->remaining && !(xEventGroupGetBits(r->events) & STOP_READER)) {
        size_t n = r->remaining < sizeof(block) ? r->remaining : sizeof(block);
        if (!get_bytes(r->src, block, n)) break;
        while (xQueueSend(r->queue, block, pdMS_TO_TICKS(20)) != pdTRUE)
            if (xEventGroupGetBits(r->events) & STOP_READER) goto done;
        r->remaining -= n;
        if (++count == READ_BLOCKS) xEventGroupSetBits(r->events, PRIMED);
    }
done:
    xEventGroupSetBits(r->events, PRIMED | READER_DONE);
    vTaskDelete(NULL);
}

static void release_reader(reader_t *r)
{
    if (r->queue) vQueueDelete(r->queue);
    if (r->events) vEventGroupDelete(r->events);
}

static bool start_reader(reader_t *r)
{
    if (!r->src->file || r->remaining <= READ_BLOCKS * READ_BYTES) return false;
    r->queue = xQueueCreate(READ_BLOCKS, READ_BYTES);
    r->events = xEventGroupCreate();
    if (!r->queue || !r->events || xTaskCreate(read_ahead,"tf_read",6144,r,1,NULL) != pdPASS) {
        release_reader(r);
        ESP_LOGW("clock_media","No prefetch memory; synchronous playback");
        return false;
    }
    xEventGroupWaitBits(r->events, PRIMED, pdFALSE, pdTRUE, portMAX_DELAY);
    return true;
}

static void pcm_slots(int32_t slots[][2], const int16_t *pcm, unsigned channels, size_t n)
{
    // +3 dB versus the original 16384 scale; full-scale PCM still has 9 dB of headroom.
    for (size_t i = 0; i < n; ++i, pcm += channels) {
        int32_t sample = channels == 2 ? (pcm[0] + pcm[1]) / 2 : pcm[0];
        slots[i][0] = slots[i][1] = sample * 23170;
    }
}

static esp_err_t play(source_t *src, bool interruptible, bool *valid, int64_t released_us)
{
    int64_t down_since = -1;
    if (interruptible) key_interrupt(&down_since);
    size_t left = 0;
    esp_err_t err = wav_data(src, &left);
    if (err != ESP_OK) return err;
    if (valid) *valid = true;
    if (interruptible && key_interrupt(&down_since)) {
        if (src->music) begin_music_stop();
        return ESP_ERR_NOT_FINISHED;
    }
    reader_t reader = {.src = src, .remaining = left};
    bool buffered = start_reader(&reader);
    unsigned waits = 0;
    int64_t max_wait = 0;
    bool first = true;
    audio_t bus = {0};
    if (buffered && (xEventGroupGetBits(reader.events) & READER_DONE) && reader.remaining)
        err = ESP_FAIL;
    else err = audio_start(&bus, false, src->rate);
    if (err == ESP_OK) {
        vTaskDelay(1); // Stable silent clocks before enabling the amplifier.
        err = gpio_set_level(PIN_AMP_SD, 1);
    }
    int16_t pcm[READ_BYTES / sizeof(int16_t)];
    size_t offset = 0;
    int32_t slots[MIC_BLOCK][2];
    for (unsigned drain = 0; err == ESP_OK && (left || drain <= DMA_BLOCKS);) {
        if (interruptible && key_interrupt(&down_since)) { err = ESP_ERR_NOT_FINISHED; break; }
        size_t n = MIC_BLOCK;
        if (left) {
            size_t stride = src->channels * sizeof(*pcm);
            if (left < n * stride) n = left / stride;
            if (buffered && !offset) {
                int64_t start = esp_timer_get_time();
                if (!uxQueueMessagesWaiting(reader.queue)) ++waits;
                while (xQueueReceive(reader.queue, pcm, pdMS_TO_TICKS(10)) != pdTRUE) {
                    if ((xEventGroupGetBits(reader.events) & READER_DONE) && !uxQueueMessagesWaiting(reader.queue)) {
                        err = ESP_FAIL;
                        break;
                    }
                    if (key_interrupt(&down_since)) { err = ESP_ERR_NOT_FINISHED; break; }
                }
                if (err != ESP_OK) break;
                int64_t waited = esp_timer_get_time() - start;
                if (waited > max_wait) max_wait = waited;
            } else if (!buffered && !get_bytes(src, pcm, n * stride)) { err = ESP_FAIL; break; }
            left -= n * stride;
            pcm_slots(slots, pcm + offset, src->channels, n);
            if (buffered) offset = (offset+n*src->channels) % (sizeof(pcm)/sizeof(*pcm));
        } else {
            memset(slots, 0, sizeof(slots));
            ++drain;
        }
        err = transfer(&bus, false, slots, n * sizeof(slots[0]));
        if (first && released_us && err == ESP_OK) {
            ESP_LOGI("clock_media","release to first PCM=%lld ms",(esp_timer_get_time()-released_us)/1000);
            first = false;
        }
    }
    if (src->music && err == ESP_ERR_NOT_FINISHED) begin_music_stop();
    err = first_error(err, audio_stop(&bus));
    if (buffered) {
        xEventGroupSetBits(reader.events, STOP_READER);
        xEventGroupWaitBits(reader.events, READER_DONE, pdFALSE, pdTRUE, portMAX_DELAY);
        release_reader(&reader);
        if (released_us || waits)
            ESP_LOGI("clock_media","prefetch waits=%u max=%lld us",waits,max_wait);
    }
    return err;
}

static esp_err_t mp3_start(source_t *src)
{
    uint8_t h[10];
    if (!get_bytes(src, h, sizeof(h))) return ESP_FAIL;
    if (memcmp(h, "ID3", 3)) return seek_to(src, 0) ? ESP_OK : ESP_FAIL;
    // Skip ID3v2 artwork without loading it into SRAM. The size is synchsafe.
    size_t size = 0;
    for (int i = 6; i < 10; ++i) {
        if (h[i] & 0x80) return ESP_ERR_INVALID_RESPONSE;
        size = (size << 7) | h[i];
    }
    if (h[3] == 4 && (h[5] & 0x10)) size += 10;
    return seek_to(src, sizeof(h) + size) ? ESP_OK : ESP_ERR_INVALID_SIZE;
}

typedef struct {
    uint8_t input[4096];
    int16_t pcm[1152 * 2];
} mp3_buffers_t;

static esp_err_t decode_mp3(source_t *src, bool playback, esp_audio_simple_dec_handle_t decoder,
                            mp3_buffers_t *buf, audio_t *bus, int64_t *down)
{
    size_t start = src->pos, offset = 0, left = 0;
    int32_t slots[MIC_BLOCK][2];
    bool refill = true;
    while (left || src->pos < src->length) {
        if (key_interrupt(down)) return ESP_ERR_NOT_FINISHED;
        if (refill) {
            if (left == sizeof(buf->input)) return ESP_ERR_INVALID_RESPONSE;
            if (left && offset) memmove(buf->input, buf->input + offset, left);
            offset = 0;
            size_t n = sizeof(buf->input) - left;
            if (n > src->length - src->pos) n = src->length - src->pos;
            if (!n) break;
            if (!src->rate && src->pos - start + n > 32768) return ESP_ERR_INVALID_RESPONSE;
            if (!get_bytes(src, buf->input + left, n)) return ESP_FAIL;
            left += n;
        }
        esp_audio_simple_dec_raw_t raw = {
            .buffer = buf->input + offset, .len = left, .eos = src->pos == src->length,
        };
        esp_audio_simple_dec_out_t out = {.buffer = (uint8_t *)buf->pcm, .len = sizeof(buf->pcm)};
        esp_audio_err_t code = esp_audio_simple_dec_process(decoder, &raw, &out);
        if (code != ESP_AUDIO_ERR_OK || raw.consumed > left) return ESP_ERR_INVALID_RESPONSE;
        offset += raw.consumed;
        left -= raw.consumed;
        refill = !left || (!raw.consumed && !out.decoded_size);
        if (!out.decoded_size) continue;
        esp_audio_simple_dec_info_t info = {0};
        if (esp_audio_simple_dec_get_info(decoder, &info) != ESP_AUDIO_ERR_OK ||
            info.bits_per_sample != 16 || (info.channel != 1 && info.channel != 2) ||
            info.sample_rate < 8000 || info.sample_rate > 48000 ||
            out.decoded_size > sizeof(buf->pcm) || out.decoded_size % (2 * info.channel))
            return ESP_ERR_NOT_SUPPORTED;
        if (!playback) return ESP_OK;
        if (!src->rate) {
            src->rate = info.sample_rate;
            esp_err_t err = audio_start(bus, false, src->rate);
            if (err != ESP_OK) return err;
            vTaskDelay(1);
            err = gpio_set_level(PIN_AMP_SD, 1);
            if (err != ESP_OK) return err;
            ESP_LOGI("clock_media", "MP3 %u Hz, %u channels", src->rate, (unsigned)info.channel);
        }
        if (src->rate != info.sample_rate) return ESP_ERR_NOT_SUPPORTED;
        size_t frames = out.decoded_size / (2 * info.channel);
        for (size_t pos = 0; pos < frames; pos += MIC_BLOCK) {
            if (key_interrupt(down)) return ESP_ERR_NOT_FINISHED;
            size_t n = frames - pos < MIC_BLOCK ? frames - pos : MIC_BLOCK;
            pcm_slots(slots, buf->pcm + pos * info.channel, info.channel, n);
            esp_err_t err = transfer(bus, false, slots, n * sizeof(slots[0]));
            if (err != ESP_OK) return err;
        }
    }
    if (!src->rate) return ESP_ERR_INVALID_RESPONSE;
    memset(slots, 0, sizeof(slots));
    for (unsigned i = 0; i <= DMA_BLOCKS; ++i) {
        if (key_interrupt(down)) return ESP_ERR_NOT_FINISHED;
        esp_err_t err = transfer(bus, false, slots, sizeof(slots));
        if (err != ESP_OK) return err;
    }
    return ESP_OK;
}

static esp_err_t mp3_file(source_t *src, bool playback, int64_t *down)
{
    esp_err_t err = mp3_start(src);
    if (err != ESP_OK) return err;
    static bool registered;
    if (!registered) {
        if (esp_mp3_dec_register() != ESP_AUDIO_ERR_OK) return ESP_FAIL;
        registered = true;
    }
    mp3_buffers_t *buf = malloc(sizeof(*buf));
    if (!buf) return ESP_ERR_NO_MEM;
    esp_audio_simple_dec_cfg_t cfg = {.dec_type = ESP_AUDIO_SIMPLE_DEC_TYPE_MP3};
    esp_audio_simple_dec_handle_t decoder = NULL;
    esp_audio_err_t code = esp_audio_simple_dec_open(&cfg, &decoder);
    if (code == ESP_AUDIO_ERR_OK) {
        audio_t bus = {0};
        err = decode_mp3(src, playback, decoder, buf, &bus, down);
        if (err == ESP_ERR_NOT_FINISHED) begin_music_stop();
        if (bus.chan) err = first_error(err, audio_stop(&bus));
        esp_audio_simple_dec_close(decoder);
    } else err = code == ESP_AUDIO_ERR_MEM_LACK ? ESP_ERR_NO_MEM : ESP_FAIL;
    free(buf);
    return err;
}

static esp_err_t from_file(const char *absolute_path, bool playback, bool *valid, int64_t released_us,
                           int64_t *music_down)
{
    if (valid) *valid = false;
    if (!absolute_path || strncmp(absolute_path, MOUNT "/", sizeof(MOUNT "/") - 1)) return ESP_ERR_INVALID_ARG;
    if (!card) return ESP_ERR_INVALID_STATE;
    FILE *file = fopen(absolute_path, "rb");
    if (!file) return errno == ENOENT ? ESP_ERR_NOT_FOUND : ESP_FAIL;
    struct stat st;
    esp_err_t err = ESP_ERR_INVALID_SIZE;
    if (!fstat(fileno(file), &st) && st.st_size >= 12 && st.st_size <= LONG_MAX) {
        source_t src = {.file = file, .length = (size_t)st.st_size,
                        .music = !strncmp(absolute_path, MOUNT "/music/", sizeof(MOUNT "/music/")-1)};
        size_t bytes = 0;
        const char *ext = strrchr(absolute_path, '.');
        if (music_down && ext && !strcasecmp(ext, ".mp3")) err = mp3_file(&src, playback, music_down);
        else err = playback ? play(&src, true, valid, released_us) : wav_data(&src, &bytes);
    }
    return first_error(err, fclose(file) ? ESP_FAIL : ESP_OK);
}

esp_err_t clock_play_wav(const char *path) { return from_file(path, true, NULL, 0, NULL); }
esp_err_t clock_play_reply(const char *path, int64_t released_us) { return from_file(path, true, NULL, released_us, NULL); }
esp_err_t clock_play_candidate(const char *path, bool *valid) { return from_file(path, true, valid, 0, NULL); }
esp_err_t clock_probe_wav(const char *path) { return from_file(path, false, NULL, 0, NULL); }

static esp_err_t play_song(char last_song[CLOCK_SONG_NAME], const char *query)
{
    music_index_t *index = NULL;
    esp_err_t err = music_index_open(MOUNT "/music/index.json", query, &index);
    if (err != ESP_OK) {
        ESP_LOGW("clock_media", "Music index: %s", esp_err_to_name(err));
        return err;
    }
    DIR *dir = index ? NULL : opendir(MOUNT "/music");
    if (!index && !dir) return errno == ENOENT ? ESP_ERR_NOT_FOUND : ESP_FAIL;
    char choice[sizeof(MOUNT "/music/") - 1 + CLOCK_SONG_NAME];
    unsigned count = 0, best = UINT_MAX;
    uint32_t best_rank = UINT32_MAX;
    bool repeat = false;
    int64_t down = -1;
    for (;;) {
        if (key_interrupt(&down)) { err = ESP_ERR_NOT_FINISHED; break; }
        unsigned score = 0;
        char indexed_name[CLOCK_SONG_NAME];
        const char *name;
        if (index) {
            err = music_index_next(index, indexed_name, &score);
            if (err == ESP_ERR_NOT_FOUND) { err = ESP_OK; break; }
            if (err != ESP_OK) break;
            if (!indexed_name[0] || score > best) continue;
            name = indexed_name;
        } else {
            errno = 0;
            struct dirent *entry = readdir(dir);
            if (!entry) { if (errno) err = ESP_FAIL; break; }
            if (entry->d_type == DT_DIR) continue;
            name = entry->d_name;
        }
        const char *ext = strrchr(name, '.');
        if (!ext || (strcasecmp(ext, ".wav") && strcasecmp(ext, ".mp3"))) continue;
        // Shuffle by random rank. Only probe tracks that could beat the current
        // playable winner, instead of opening every MP3 decoder between songs.
        bool previous = !strcasecmp(name, last_song);
        uint32_t rank = 0;
        if (!index) {
            rank = esp_random();
            if (count && (previous || rank >= best_rank)) continue;
        }
        char path[sizeof(choice)];
        int len = snprintf(path, sizeof(path), MOUNT "/music/%s", name);
        if (len < 0 || (size_t)len >= sizeof(path)) continue;
        esp_err_t probe = from_file(path, false, NULL, 0, &down);
        if (probe == ESP_ERR_NOT_FINISHED || probe == ESP_ERR_NO_MEM) { err = probe; break; }
        if (probe != ESP_OK) continue;
        if (score < best) {
            best = score;
            count = 0;
            repeat = false;
        }
        if (previous) { repeat = true; continue; }
        ++count;
        if (!index || esp_random() % count == 0) {
            best_rank = rank;
            memcpy(choice, path, len+1);
        }
    }
    if (err == ESP_ERR_NOT_FINISHED && !stop_events) begin_music_stop();
    music_index_close(index);
    if (dir && closedir(dir) && err == ESP_OK) err = ESP_FAIL;
    if (err != ESP_OK) return err;
    if (!count) {
        if (!repeat) return ESP_ERR_NOT_FOUND;
        snprintf(choice, sizeof(choice), MOUNT "/music/%s", last_song);
    }
    ESP_LOGI("clock_media", "Music distance=%u, replay=%d", best, !count);
    err = from_file(choice, true, NULL, 0, &down);
    if (err == ESP_OK || err == ESP_ERR_NOT_FINISHED)
        strlcpy(last_song, choice + sizeof(MOUNT "/music/") - 1, CLOCK_SONG_NAME);
    return err;
}

esp_err_t clock_play_music(char last_song[CLOCK_SONG_NAME], const char *query, bool *pressed_again)
{
    esp_err_t err = play_song(last_song, query);
    *pressed_again = err == ESP_ERR_NOT_FINISHED && music_stop_repressed();
    return err;
}

esp_err_t clock_play_wav_buffer(const void *wav, size_t bytes)
{
    if (!wav) return ESP_ERR_INVALID_ARG;
    source_t src = {.buffer = wav, .length = bytes};
    return play(&src, false, NULL, 0);
}

typedef int16_t pcm_block_t[MIC_BLOCK];
enum { HELD = BIT0, READY = BIT1, DONE = BIT2, CANCEL = BIT3, PREROLL_BLOCKS = 80 };
typedef struct {
    QueueHandle_t pcm;
    EventGroupHandle_t events;
    int64_t start, up_since;
    time_t released;
    bool held, two_seconds;
    esp_err_t result;
} take_t;

static bool update_key(take_t *t, int64_t now)
{
    if (gpio_get_level(PIN_KEY)) {
        if (t->up_since < 0) {
            t->up_since = now;
            t->released = time(NULL);
        }
    } else {
        t->up_since = -1;
    }
    if ((t->up_since < 0 ? now : t->up_since) - t->start >= HOLD_US) t->held = true;
    return t->up_since >= 0 && now - t->up_since >= DEBOUNCE_US;
}

static bool audible_block(const int16_t *pcm)
{
    int64_t sum = 0, squares = 0;
    for (unsigned i = 0; i < MIC_BLOCK; ++i) {
        sum += pcm[i];
        squares += pcm[i] * pcm[i];
    }
    // AC RMS in compensated PCM counts. This rejects quiet/stuck inputs, not arbitrary room noise.
    const int64_t gate = 64 * MIC_PCM_GAIN;
    return squares * MIC_BLOCK - sum * sum >= gate * gate * MIC_BLOCK * MIC_BLOCK;
}

static void capture_task(void *arg)
{
    take_t *t = arg;
    audio_t bus = {0};
    esp_err_t err = audio_start(&bus, true, MIC_RATE);
    int32_t slots[MIC_BLOCK][2];
    pcm_block_t pcm;
    mic_pcm_t filter = {0};
    unsigned blocks = 0, active = 0;
    bool sound = false, committed = false, queue_full = false;
    for (;;) {
        int64_t now = esp_timer_get_time();
        bool was_held = t->held;
        bool released = update_key(t, now);
        if (t->held && !was_held) xEventGroupSetBits(t->events, HELD);
        if (released || now - t->start >= LIMIT_US || blocks == MAX_BLOCKS ||
            (xEventGroupGetBits(t->events) & CANCEL)) break;
        if (err != ESP_OK) {
            // A missing microphone must not turn a short offline clock request into an error.
            if (t->held) break;
            vTaskDelay(1);
            continue;
        }
        err = transfer(&bus, true, slots, sizeof(slots));
        if (err != ESP_OK) continue;
        for (unsigned i = 0; i < MIC_BLOCK; ++i) pcm[i] = mic_pcm_sample(&filter, slots[i][0]);
        ++blocks;
        if (blocks * MIC_BLOCK >= MIC_RATE * 2 && t->up_since < 0) t->two_seconds = true;
        if (blocks <= SETTLE_BLOCKS) continue; // Cold/unknown INMP441: 327680 BCLK edges.
        if (!sound) {
            active = audible_block(pcm) ? active + 1 : 0;
            sound = active >= 5;
        }
        // Until eligible, retain the onset, not seconds of preceding silence. Leave space for SD stalls.
        if (!committed && uxQueueMessagesWaiting(t->pcm) >= PREROLL_BLOCKS)
            xQueueReceive(t->pcm, slots, 0);
        if (xQueueSend(t->pcm, pcm, 0) != pdTRUE) {
            queue_full = true;
            err = ESP_ERR_INVALID_RESPONSE; // Never submit a take with missing frames.
            continue;
        }
        if (!committed && t->held && sound && blocks - SETTLE_BLOCKS >= 25) {
            committed = true;
            xEventGroupSetBits(t->events, READY);
        }
    }
    err = first_error(err, audio_stop(&bus));
    if (bus.overflow || err == ESP_ERR_INVALID_RESPONSE) {
        ESP_LOGW("clock_media", "Capture dropped frames: DMA=%d queue=%d blocks=%u; not submitting",
                 bus.overflow, queue_full, blocks);
        err = ESP_ERR_INVALID_RESPONSE;
    }
    t->result = !t->held ? ESP_OK : err != ESP_OK ? err : committed ? ESP_OK : ESP_ERR_NOT_FOUND;
    xEventGroupSetBits(t->events, DONE);
    vTaskDelete(NULL);
}

enum { PATH_CAP = sizeof(TMP "/INFFFFFF.WAV") };

static int new_take(char name[PATH_CAP])
{
    if (mkdir(TMP, 0700) && errno != EEXIST) return -1;
    for (unsigned i = 0; i < 12; ++i) {
        snprintf(name, PATH_CAP, TMP "/IN%06" PRIX32 ".WAV", esp_random() & UINT32_C(0xFFFFFF));
        int fd = open(name, O_CREAT | O_EXCL | O_WRONLY, 0600);
        if (fd >= 0 || errno != EEXIST) return fd;
    }
    return -1;
}

static bool write_all(int fd, const void *input, size_t left)
{
    const uint8_t *p = input;
    while (left) {
        ssize_t n = write(fd, p, left);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return false;
        left -= n;
        p += n;
    }
    return true;
}

static esp_err_t save_take(take_t *t, const char *name, int fd)
{
    static pcm_block_t batch[8];
    unsigned used = 0, samples = 0;
    wav_header_t header = mic_wav_header(0);
    bool ok = write_all(fd, &header, sizeof(header));
    while (ok) {
        bool done = (xEventGroupGetBits(t->events) & DONE) != 0;
        if (xQueueReceive(t->pcm, batch[used], done ? 0 : pdMS_TO_TICKS(40)) != pdTRUE) {
            if (done) break;
            continue;
        }
        samples += MIC_BLOCK;
        if (++used == sizeof(batch) / sizeof(*batch)) {
            ok = write_all(fd, batch, sizeof(batch));
            used = 0;
        }
    }
    if (!ok) xEventGroupSetBits(t->events, CANCEL);
    xEventGroupWaitBits(t->events, DONE, pdFALSE, pdTRUE, portMAX_DELAY);
    esp_err_t err = ok ? t->result : ESP_FAIL;
    if (err == ESP_OK) {
        header = mic_wav_header(samples);
        if (!write_all(fd, batch, used * sizeof(*batch)) || lseek(fd, 0, SEEK_SET) != 0 ||
            !write_all(fd, &header, sizeof(header)) || fsync(fd)) err = ESP_FAIL;
    }
    if (close(fd)) err = ESP_FAIL;
    if (err != ESP_OK) ESP_LOGW("clock_media", "Uncommitted take %s; not reused or removed", name);
    return err;
}

esp_err_t clock_record_key(char *path, size_t capacity, bool *long_press, time_t *released_at,
                           int64_t *released_us, bool *two_seconds)
{
    if (!path || !capacity || !long_press || !released_us || !two_seconds) return ESP_ERR_INVALID_ARG;
    *two_seconds = false;
    path[0] = '\0';
    *long_press = false;
    take_t t = {.start = esp_timer_get_time(), .up_since = -1, .released = time(NULL)};
    if (released_at) *released_at = t.released;
    // Fast GPIO wake: snapshot the first high, not the end of debounce or a card operation.
    while (gpio_get_level(PIN_KEY)) {
        if (update_key(&t, esp_timer_get_time())) {
            if (released_at) *released_at = t.released;
            return ESP_OK;
        }
        vTaskDelay(1);
    }
    t.up_since = -1;
    t.pcm = xQueueCreate(QUEUE_BLOCKS, sizeof(pcm_block_t));
    t.events = xEventGroupCreate();
    esp_err_t err = ESP_OK;
    if (!t.pcm || !t.events || xTaskCreate(capture_task, "clock_mic", 5120, &t, 6, NULL) != pdPASS) {
        while (!update_key(&t, esp_timer_get_time()) && !t.held) vTaskDelay(1);
        if (t.held) err = ESP_ERR_NO_MEM;
    } else {
        // Capture/debounce runs independently during slow mount, file creation and sector writes.
        EventBits_t bits = xEventGroupWaitBits(t.events, HELD | DONE, pdFALSE, pdFALSE, portMAX_DELAY);
        if (bits & HELD) {
            err = capacity < PATH_CAP ? ESP_ERR_INVALID_SIZE : clock_card_mount();
            if (err == ESP_OK)
                bits = xEventGroupWaitBits(t.events, READY | DONE, pdFALSE, pdFALSE, portMAX_DELAY);
            if (err == ESP_OK && (bits & READY) && (!(bits & DONE) || t.result == ESP_OK)) {
                char name[PATH_CAP];
                int fd = new_take(name);
                err = fd < 0 ? ESP_FAIL : save_take(&t, name, fd);
                if (err == ESP_OK) memcpy(path, name, strlen(name) + 1);
            }
        }
        if (err != ESP_OK) xEventGroupSetBits(t.events, CANCEL);
        xEventGroupWaitBits(t.events, DONE, pdFALSE, pdTRUE, portMAX_DELAY);
        err = first_error(err, t.result);
    }
    *long_press = t.held;
    *two_seconds = t.two_seconds;
    *released_us = t.up_since >= 0 ? t.up_since : esp_timer_get_time();
    if (released_at) *released_at = t.released;
    if (t.events) vEventGroupDelete(t.events);
    if (t.pcm) vQueueDelete(t.pcm);
    return err;
}
