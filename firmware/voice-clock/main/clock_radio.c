#include "clock_radio.h"

#include <stdio.h>
#include <stdlib.h>
#include "clock_net_store.h"
#include "esp_audio_simple_dec.h"
#include "esp_mp3_dec.h"
#include "esp_crt_bundle.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "mbedtls/platform_util.h"

enum { STOP = BIT0, DONE = BIT1, BLOCKS = 8, PREFILL = 6 };
typedef struct {
    int len;
    uint8_t bytes[1024];
} packet_t;

struct clock_radio {
    QueueHandle_t queue;
    EventGroupHandle_t events;
    esp_audio_simple_dec_handle_t decoder;
    esp_audio_simple_dec_raw_t raw;
    packet_t input;
    int16_t output[1152 * 2];
    unsigned station;
    bool primed;
    unsigned frames;
    int64_t deadline;
};

static void download(void *arg)
{
    clock_radio_t *r = arg;
    static const unsigned ids[] = {274, 273, 267, 266, 270, 15318317};
    _Static_assert(sizeof(ids)/sizeof(*ids) == CLOCK_STATIONS, "station list mismatch");
    char url[72];
    snprintf(url, sizeof(url), "https://lhttp.qtfm.cn/live/%u/64k.mp3", ids[r->station]);
    esp_http_client_config_t config = {
        .url = url, .crt_bundle_attach = esp_crt_bundle_attach,
        .buffer_size = 2048, .timeout_ms = 12000,
    };
    esp_http_client_handle_t http = esp_http_client_init(&config);
    if (http) {
        esp_err_t err = esp_http_client_set_header(http, "Accept", "audio/mpeg");
        if (err == ESP_OK) err = esp_http_client_set_header(http, "Icy-MetaData", "0");
        int64_t start = esp_timer_get_time();
        if (err == ESP_OK) err = esp_http_client_open(http, 0);
        ESP_LOGI("clock_radio", "HTTPS %s in %lld ms", esp_err_to_name(err),
                 (esp_timer_get_time()-start)/1000);
        if (err == ESP_OK) err = esp_http_client_set_timeout_ms(http, 8000);
        if (err == ESP_OK && !(xEventGroupGetBits(r->events) & STOP)) {
            int64_t length = esp_http_client_fetch_headers(http);
            int status = esp_http_client_get_status_code(http);
            ESP_LOGI("clock_radio", "station=%u HTTP=%d", r->station, status);
            if (length >= 0 && (status == 200 || status == 206) &&
                esp_http_client_set_timeout_ms(http, 1000) == ESP_OK) {
                packet_t packet = {0};
                unsigned bytes = 0, waits = 0;
                while (!(xEventGroupGetBits(r->events) & STOP)) {
                    packet.len = esp_http_client_read(http, (char *)packet.bytes, sizeof(packet.bytes));
                    if (packet.len == -ESP_ERR_HTTP_EAGAIN) {
                        if (!waits++) ESP_LOGW("clock_radio", "Waiting for stream after %u bytes", bytes);
                        vTaskDelay(1);
                        continue;
                    }
                    if (packet.len <= 0) {
                        ESP_LOGW("clock_radio", "Stream read ended: %d", packet.len);
                        break;
                    }
                    if (!bytes) ESP_LOGI("clock_radio", "First MP3 packet in %lld ms",
                                         (esp_timer_get_time()-start)/1000);
                    bytes += packet.len;
                    while (xQueueSend(r->queue, &packet, pdMS_TO_TICKS(20)) != pdTRUE)
                        if (xEventGroupGetBits(r->events) & STOP) break;
                }
                ESP_LOGI("clock_radio", "Received %u bytes, read timeouts=%u", bytes, waits);
            }
            esp_http_client_close(http);
        } else if (err != ESP_OK) ESP_LOGW("clock_radio", "HTTPS: %s", esp_err_to_name(err));
        esp_http_client_cleanup(http);
    }
    xEventGroupSetBits(r->events, DONE);
    vTaskDelete(NULL);
}

esp_err_t clock_radio_open(clock_radio_t **radio)
{
    clock_settings_t settings = {0};
    esp_err_t err = clock_store_load(&settings);
    unsigned station = settings.station;
    mbedtls_platform_zeroize(&settings, sizeof(settings));
    if (err != ESP_OK) return err;
    err = esp_wifi_set_ps(WIFI_PS_NONE);
    if (err != ESP_OK) return err;
    static bool registered;
    if (!registered) {
        if (esp_mp3_dec_register() != ESP_AUDIO_ERR_OK) return ESP_FAIL;
        registered = true;
    }
    clock_radio_t *r = calloc(1, sizeof(*r));
    if (!r) return ESP_ERR_NO_MEM;
    r->station = station;
    r->deadline = esp_timer_get_time() + 25000000;
    r->queue = xQueueCreate(BLOCKS, sizeof(packet_t));
    r->events = xEventGroupCreate();
    esp_audio_simple_dec_cfg_t cfg = {.dec_type = ESP_AUDIO_SIMPLE_DEC_TYPE_MP3};
    if (!r->queue || !r->events ||
        esp_audio_simple_dec_open(&cfg, &r->decoder) != ESP_AUDIO_ERR_OK ||
        xTaskCreate(download, "radio_http", 8192, r, 2, NULL) != pdPASS) {
        if (r->decoder) esp_audio_simple_dec_close(r->decoder);
        if (r->queue) vQueueDelete(r->queue);
        if (r->events) vEventGroupDelete(r->events);
        free(r);
        return ESP_ERR_NO_MEM;
    }
    *radio = r;
    return ESP_OK;
}

esp_err_t clock_radio_poll(clock_radio_t *r, radio_frame_t *frame)
{
    frame->frames = 0;
    if (esp_timer_get_time() >= r->deadline) return ESP_ERR_TIMEOUT;
    if (xEventGroupGetBits(r->events) & DONE) return ESP_FAIL;
    if (!r->primed) {
        if (uxQueueMessagesWaiting(r->queue) < PREFILL) { vTaskDelay(1); return ESP_OK; }
        r->primed = true;
        ESP_LOGI("clock_radio", "Buffered %u blocks", (unsigned)uxQueueMessagesWaiting(r->queue));
    }
    if (!r->raw.len) {
        if (xQueueReceive(r->queue, &r->input, 1) != pdTRUE) {
            r->primed = false;
            return ESP_OK;
        }
        r->raw = (esp_audio_simple_dec_raw_t){.buffer = r->input.bytes, .len = r->input.len};
    }
    esp_audio_simple_dec_out_t out = {.buffer = (uint8_t *)r->output, .len = sizeof(r->output)};
    r->raw.consumed = 0;
    esp_audio_err_t code = esp_audio_simple_dec_process(r->decoder, &r->raw, &out);
    if (code != ESP_AUDIO_ERR_OK || r->raw.consumed > r->raw.len ||
        (!r->raw.consumed && !out.decoded_size)) {
        ESP_LOGW("clock_radio", "MP3 decode=%d", (int)code);
        return ESP_ERR_INVALID_RESPONSE;
    }
    r->raw.buffer += r->raw.consumed;
    r->raw.len -= r->raw.consumed;
    if (!out.decoded_size) return ESP_OK;
    esp_audio_simple_dec_info_t info = {0};
    if (esp_audio_simple_dec_get_info(r->decoder, &info) != ESP_AUDIO_ERR_OK ||
        info.bits_per_sample != 16 || (info.channel != 1 && info.channel != 2) ||
        info.sample_rate < 8000 || info.sample_rate > 48000 ||
        out.decoded_size > sizeof(r->output) || out.decoded_size % (2 * info.channel))
        return ESP_ERR_NOT_SUPPORTED;
    *frame = (radio_frame_t){.pcm = r->output, .frames = out.decoded_size / (2 * info.channel),
                             .channels = info.channel, .rate = info.sample_rate};
    ++r->frames;
    r->deadline = esp_timer_get_time() + 12000000;
    return ESP_OK;
}

void clock_radio_close(clock_radio_t *r)
{
    xEventGroupSetBits(r->events, STOP);
    xEventGroupWaitBits(r->events, DONE, pdFALSE, pdTRUE, portMAX_DELAY);
    ESP_LOGI("clock_radio", "Decoded frames=%u", r->frames);
    esp_audio_simple_dec_close(r->decoder);
    vQueueDelete(r->queue);
    vEventGroupDelete(r->events);
    free(r);
}
