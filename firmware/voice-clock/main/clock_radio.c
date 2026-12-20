#include "clock_radio.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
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
#include "freertos/stream_buffer.h"
#include "freertos/task.h"
#include "mbedtls/platform_util.h"

enum { STOP = BIT0, DONE = BIT1, READY = BIT2, CHUNK = 2048, PREFILL = 8 * CHUNK };

struct clock_radio {
    StreamBufferHandle_t stream;
    EventGroupHandle_t events;
    esp_audio_simple_dec_handle_t decoder;
    uint8_t input[2 * CHUNK];
    size_t offset, left;
    int16_t output[1152 * 2];
    unsigned station, frames;
    bool primed, need_input;
    int64_t deadline;
};

static esp_err_t http_event(esp_http_client_event_t *event)
{
    if (event->event_id == HTTP_EVENT_ON_HEADER && event->header_key &&
        !strcasecmp(event->header_key, "icy-metaint") && event->header_value &&
        atoi(event->header_value) > 0) *(bool *)event->user_data = true;
    return ESP_OK;
}

static esp_err_t receive_station(clock_radio_t *r, const char *url, size_t *bytes)
{
    bool metadata = false;
    esp_http_client_config_t config = {
        .url = url, .crt_bundle_attach = esp_crt_bundle_attach, .keep_alive_enable = true,
        .buffer_size = CHUNK, .timeout_ms = 12000, .event_handler = http_event, .user_data = &metadata,
    };
    esp_http_client_handle_t http = esp_http_client_init(&config);
    if (!http) return ESP_ERR_NO_MEM;
    esp_err_t err = esp_http_client_set_header(http, "Icy-MetaData", "0");
    if (err == ESP_OK) err = esp_http_client_set_header(http, "Accept", "audio/mpeg");
    if (err == ESP_OK) err = esp_http_client_set_header(http, "User-Agent", "TalkingFlower/1.0");
    if (err == ESP_OK) err = esp_http_client_open(http, 0);
    if (err == ESP_OK && !(xEventGroupGetBits(r->events) & STOP)) {
        int64_t length = esp_http_client_fetch_headers(http);
        int status = esp_http_client_get_status_code(http);
        ESP_LOGI("clock_radio", "station=%u HTTP=%d", r->station, status);
        if (length < 0 || (status != 200 && status != 206)) err = ESP_ERR_INVALID_RESPONSE;
        else if (metadata) err = ESP_ERR_NOT_SUPPORTED;
        else err = esp_http_client_set_timeout_ms(http, 1500);
    }
    uint8_t buf[CHUNK];
    unsigned waits = 0;
    int64_t prefill_until = 0;
    while (err == ESP_OK && !(xEventGroupGetBits(r->events) & STOP)) {
        int n = esp_http_client_read(http, (char *)buf, sizeof(buf));
        if (*bytes < PREFILL && prefill_until && esp_timer_get_time() >= prefill_until) {
            err = ESP_ERR_TIMEOUT;
            break;
        }
        if (n == -ESP_ERR_HTTP_EAGAIN) {
            if (++waits > 5) err = ESP_ERR_TIMEOUT;
            continue;
        }
        if (n <= 0) { err = ESP_ERR_INVALID_RESPONSE; break; }
        waits = 0;
        if (!*bytes) {
            prefill_until = esp_timer_get_time() + 6000000;
            ESP_LOGI("clock_radio", "First MP3 packet: %d bytes", n);
        }
        *bytes += n;
        size_t sent = 0;
        while (sent < (size_t)n && !(xEventGroupGetBits(r->events) & STOP))
            sent += xStreamBufferSend(r->stream, buf + sent, n - sent, pdMS_TO_TICKS(20));
        if (*bytes >= PREFILL && *bytes - n < PREFILL) xEventGroupSetBits(r->events, READY);
    }
    esp_http_client_cleanup(http);
    return err;
}

static void download(void *arg)
{
    clock_radio_t *r = arg;
    static const unsigned ids[] = {274, 273, 267, 266, 270, 15318317};
    _Static_assert(sizeof(ids)/sizeof(*ids) == CLOCK_STATIONS, "station list mismatch");
    char url[72];
    int64_t first_until = r->deadline;
    for (unsigned attempt = 0; !(xEventGroupGetBits(r->events) & STOP); ++attempt) {
        snprintf(url, sizeof(url), "https://%s/live/%u/64k.mp3",
                 attempt % 2 ? "lhttp.qtfm.cn" : "lhttp-hw.qtfm.cn", ids[r->station]);
        size_t bytes = 0;
        esp_err_t err = receive_station(r, url, &bytes);
        ESP_LOGI("clock_radio", "Received %u bytes: %s", (unsigned)bytes, esp_err_to_name(err));
        if (bytes >= PREFILL || err == ESP_ERR_NO_MEM || err == ESP_ERR_NOT_SUPPORTED ||
            esp_timer_get_time() + 3000000 >= first_until) break;
        if (xStreamBufferReset(r->stream) != pdPASS) break;
        if (xEventGroupWaitBits(r->events, STOP, pdFALSE, pdFALSE, pdMS_TO_TICKS(3000)) & STOP) break;
    }
    xEventGroupSetBits(r->events, DONE);
    vTaskDelete(NULL);
}

static void release_radio(clock_radio_t *r)
{
    if (r->decoder) esp_audio_simple_dec_close(r->decoder);
    if (r->stream) vStreamBufferDelete(r->stream);
    if (r->events) vEventGroupDelete(r->events);
    free(r);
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
    r->stream = xStreamBufferCreate(12 * CHUNK, 1);
    r->events = xEventGroupCreate();
    esp_audio_simple_dec_cfg_t cfg = {.dec_type = ESP_AUDIO_SIMPLE_DEC_TYPE_MP3};
    if (!r->stream || !r->events ||
        esp_audio_simple_dec_open(&cfg, &r->decoder) != ESP_AUDIO_ERR_OK ||
        xTaskCreate(download, "radio_http", 10240, r, 2, NULL) != pdPASS) {
        release_radio(r);
        return ESP_ERR_NO_MEM;
    }
    *radio = r;
    return ESP_OK;
}

esp_err_t clock_radio_poll(clock_radio_t *r, radio_frame_t *frame)
{
    frame->frames = 0;
    if (esp_timer_get_time() >= r->deadline) return ESP_ERR_TIMEOUT;
    EventBits_t bits = xEventGroupGetBits(r->events);
    bool done = bits & DONE;
    if (!r->primed) {
        if (!(bits & READY) || xStreamBufferBytesAvailable(r->stream) < 3 * CHUNK) {
            if (done) return ESP_FAIL;
            vTaskDelay(1);
            return ESP_OK;
        }
        r->primed = true;
    }
    if (!r->left || r->need_input) {
        if (r->left == sizeof(r->input)) return ESP_ERR_INVALID_RESPONSE;
        if (r->left && r->offset) memmove(r->input, r->input + r->offset, r->left);
        r->offset = 0;
        size_t got = xStreamBufferReceive(r->stream, r->input + r->left, sizeof(r->input)-r->left, 1);
        if (!got) {
            r->primed = false;
            return done ? ESP_FAIL : ESP_OK;
        }
        r->left += got;
    }
    esp_audio_simple_dec_raw_t raw = {.buffer = r->input + r->offset, .len = r->left};
    esp_audio_simple_dec_out_t out = {.buffer = (uint8_t *)r->output, .len = sizeof(r->output)};
    esp_audio_err_t code = esp_audio_simple_dec_process(r->decoder, &raw, &out);
    if (code != ESP_AUDIO_ERR_OK || raw.consumed > r->left) {
        ESP_LOGW("clock_radio", "MP3 decode=%d", (int)code);
        return ESP_ERR_INVALID_RESPONSE;
    }
    r->offset += raw.consumed;
    r->left -= raw.consumed;
    r->need_input = !raw.consumed && !out.decoded_size;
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
    release_radio(r);
}
