#include "clock_cloud.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "mbedtls/platform_util.h"

typedef struct {
    int fd;
    size_t pcm, buffered, used, string_start;
    uint8_t block[1024], quad[4], prefix[4];
    unsigned qlen, depth, events;
    bool padded, nonzero, done, quoted, escaped, data_key, data_value, audio, saw_audio;
    char meta[2048];
} tts_t;

static bool space(char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; }

static esp_err_t flush(tts_t *s)
{
    if (s->buffered && write(s->fd, s->block, s->buffered) != (ssize_t)s->buffered) return ESP_FAIL;
    s->buffered = 0;
    return ESP_OK;
}

static esp_err_t pcm_byte(tts_t *s, uint8_t byte)
{
    if (s->pcm == CLOUD_MAX_PCM) return ESP_ERR_INVALID_SIZE;
    if (s->pcm < sizeof(s->prefix)) s->prefix[s->pcm] = byte;
    s->pcm++;
    s->nonzero |= byte != 0;
    s->block[s->buffered++] = byte;
    return s->buffered == sizeof(s->block) ? flush(s) : ESP_OK;
}

static esp_err_t decode_char(tts_t *s, unsigned char c)
{
    if (s->padded) return ESP_ERR_INVALID_RESPONSE;
    int v = c >= 'A' && c <= 'Z' ? c-'A' : c >= 'a' && c <= 'z' ? c-'a'+26 :
            c >= '0' && c <= '9' ? c-'0'+52 : c == '+' ? 62 : c == '/' ? 63 : c == '=' ? 64 : -1;
    if (v < 0) return ESP_ERR_INVALID_RESPONSE;
    uint8_t *q = s->quad;
    q[s->qlen++] = v;
    if (s->qlen != 4) return ESP_OK;
    s->qlen = 0;
    if (q[0] == 64 || q[1] == 64 || (q[2] == 64 && (q[3] != 64 || (q[1] & 15))) ||
        (q[2] != 64 && q[3] == 64 && (q[2] & 3))) return ESP_ERR_INVALID_RESPONSE;
    s->padded = q[3] == 64;
    esp_err_t err = pcm_byte(s, (q[0] << 2) | (q[1] >> 4));
    if (err == ESP_OK && q[2] != 64) err = pcm_byte(s, (q[1] << 4) | (q[2] >> 2));
    if (err == ESP_OK && q[3] != 64) err = pcm_byte(s, (q[2] << 6) | q[3]);
    return err;
}

static esp_err_t event_done(tts_t *s)
{
    s->meta[s->used] = 0;
    cJSON *event = cloud_object(s->meta, s->used);
    if (!event) return ESP_ERR_INVALID_RESPONSE;
    // Validate the entire event (not only the data field), regardless of JSON key order.
    unsigned codes = 0, datas = 0;
    bool valid = true, terminal = false;
    for (cJSON *v = event->child; v; v = v->next) {
        if (!strcmp(v->string, "code")) {
            ++codes;
            valid &= cJSON_IsNumber(v) && (v->valuedouble == 0 || v->valuedouble == 20000000);
            terminal = v->valuedouble == 20000000;
        } else if (!strcmp(v->string, "data")) {
            ++datas;
            valid &= cJSON_IsNull(v) || (s->saw_audio && cJSON_IsString(v) && !*v->valuestring);
        }
    }
    cloud_delete_object(event);
    if (!valid || codes != 1 || datas > 1 || ++s->events > 2048) return ESP_ERR_INVALID_RESPONSE;
    s->done = terminal;
    s->used = 0;
    s->data_key = s->data_value = s->saw_audio = false;
    return ESP_OK;
}

// Keep only the event envelope. The top-level data string can exceed C3 heap;
// replace its contents with "" while validating/decoding it straight to the private WAV.
static esp_err_t tts_chunk(void *ctx, const char *chunk, size_t n)
{
    tts_t *s = ctx;
    for (size_t i = 0; i < n; ++i) {
        char ch = chunk[i];
        if (!s->depth) {
            if (space(ch)) continue;
            if (ch != '{' || s->done) return ESP_ERR_INVALID_RESPONSE;
        }
        if (s->audio) {
            if (s->escaped) {
                if (ch != '/') return ESP_ERR_INVALID_RESPONSE;
                s->escaped = false;
            } else if (ch == '\\') {
                s->escaped = true;
                continue;
            } else if (ch == '"') {
                if (s->qlen) return ESP_ERR_INVALID_RESPONSE;
                s->audio = s->quoted = false;
                s->meta[s->used++] = '"'; // room was reserved with the opening quote
                continue;
            }
            esp_err_t err = decode_char(s, ch);
            if (err != ESP_OK) return err;
            continue;
        }
        if (s->used + 2 >= sizeof(s->meta)) return ESP_ERR_INVALID_SIZE;
        s->meta[s->used++] = ch;
        if (s->quoted) {
            if (s->escaped) s->escaped = false;
            else if (ch == '\\') s->escaped = true;
            else if (ch == '"') {
                s->quoted = false;
                s->data_key = s->depth == 1 && s->used - s->string_start == 6 &&
                              !memcmp(s->meta + s->string_start, "\"data\"", 6);
            }
        } else if (!space(ch)) {
            if (ch == '"') {
                s->string_start = s->used - 1;
                s->quoted = true;
                if (s->data_value) {
                    if (s->saw_audio) return ESP_ERR_INVALID_RESPONSE;
                    s->audio = s->saw_audio = true;
                    s->qlen = 0;
                    s->padded = false;
                }
            } else if (ch == '{' || ch == '[') {
                if (++s->depth > 12) return ESP_ERR_INVALID_RESPONSE;
            } else if (ch == '}' || ch == ']') {
                if (!--s->depth) {
                    esp_err_t err = event_done(s);
                    if (err != ESP_OK) return err;
                }
            }
            s->data_value = ch == ':' && s->data_key;
            s->data_key = false;
        }
    }
    return ESP_OK;
}

esp_err_t clock_cloud_tts(const char *key, char *text, int fd, int64_t until, size_t *pcm)
{
    static const char fmt[] = "{\"user\":{\"uid\":\"flower\"},\"event\":200,\"req_params\":{\"text\":%s,"
        "\"speaker\":\"S_yOMisdm22\",\"audio_params\":{\"format\":\"pcm\",\"sample_rate\":16000}}}";
    char *quoted = cloud_json_quote(text), *body = NULL;
    cloud_free_text(text);
    if (quoted && asprintf(&body, fmt, quoted) < 0) body = NULL;
    cloud_free_text(quoted);
    if (!body) return ESP_ERR_NO_MEM;
    tts_t *s = calloc(1, sizeof(*s));
    if (!s) { cloud_free_text(body); return ESP_ERR_NO_MEM; }
    s->fd = fd;
    char id[37], headers[425];
    cloud_uuid(id);
    int n = snprintf(headers, sizeof(headers), "X-Api-Key: %s\r\nX-Api-Resource-Id: seed-icl-2.0\r\n"
                     "X-Api-Connect-Id: %s\r\n", key, id);
    esp_err_t err = n > 0 && n < sizeof(headers) ?
        cloud_post(CLOUD_SPEECH_HOST, "/api/v3/tts/unidirectional", headers, body, until,
                   2*1024*1024, tts_chunk, s) : ESP_ERR_INVALID_SIZE;
    mbedtls_platform_zeroize(headers, sizeof(headers));
    cloud_free_text(body);
    if (err == ESP_OK && (!s->done || s->depth || !s->nonzero || (s->pcm & 1) ||
                          !memcmp(s->prefix, "RIFF", 4))) err = ESP_ERR_INVALID_RESPONSE;
    if (err == ESP_OK) err = flush(s);
    if (err == ESP_OK) *pcm = s->pcm;
    mbedtls_platform_zeroize(s, sizeof(*s));
    free(s);
    return err;
}
