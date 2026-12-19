#include "clock_cloud.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>
#include "esp_random.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "mbedtls/base64.h"
#include "mbedtls/platform_util.h"
#include "mbedtls/sha1.h"
#include "miniz.h"

enum { AUDIO_BLOCK = 6400, ASR_MESSAGE_MAX = 8192 };
_Static_assert(AUDIO_BLOCK + 8 <= ASR_MESSAGE_MAX, "ASR frame exceeds shared buffer");

static const char meta[] =
    "{\"user\":{\"uid\":\"flower\"},\"audio\":{\"format\":\"pcm\",\"codec\":\"raw\",\"rate\":16000,"
    "\"bits\":16,\"channel\":1,\"language\":\"zh-CN\"},\"request\":{\"model_name\":\"bigmodel\","
    "\"result_type\":\"full\",\"enable_itn\":true,\"enable_punc\":true,\"enable_ddc\":false,\"show_utterances\":false}}";

static esp_err_t read_exact(cloud_link_t *link, uint8_t *p, size_t n)
{
    while (n) {
        size_t got;
        esp_err_t err = cloud_read(link, p, n, &got);
        if (err != ESP_OK) return err;
        p += got;
        n -= got;
    }
    return ESP_OK;
}

static esp_err_t read_line(cloud_link_t *link, char *line, size_t cap)
{
    for (size_t i = 0; i + 1 < cap; ++i) {
        uint8_t c;
        esp_err_t err = read_exact(link, &c, 1);
        if (err != ESP_OK) return err;
        if (c == '\r') {
            err = read_exact(link, &c, 1);
            if (err != ESP_OK) return err;
            line[i] = 0;
            return c == '\n' ? ESP_OK : ESP_ERR_INVALID_RESPONSE;
        }
        if (c < 32 && c != '\t') return ESP_ERR_INVALID_RESPONSE;
        line[i] = c;
    }
    return ESP_ERR_INVALID_SIZE;
}

static bool has_upgrade(const char *p)
{
    while (*p) {
        p += strspn(p, " \t,");
        size_t n = strcspn(p, " \t,");
        if (n == 7 && !strncasecmp(p, "upgrade", 7)) return true;
        p += n;
    }
    return false;
}

static esp_err_t handshake(cloud_link_t *link, const char *api_key)
{
    uint8_t nonce[16], digest[20];
    char key[25], expected[29], challenge[64], id[37], buf[1024];
    size_t olen;
    esp_fill_random(nonce, sizeof(nonce));
    cloud_uuid(id);
    if (mbedtls_base64_encode((uint8_t *)key, sizeof(key), &olen, nonce, sizeof(nonce))) return ESP_FAIL;
    int n = snprintf(challenge, sizeof(challenge), "%s258EAFA5-E914-47DA-95CA-C5AB0DC85B11", key);
    if (mbedtls_sha1((uint8_t *)challenge, n, digest) ||
        mbedtls_base64_encode((uint8_t *)expected, sizeof(expected), &olen, digest, sizeof(digest))) return ESP_FAIL;
    n = snprintf(buf, sizeof(buf), "GET /api/v3/sauc/bigmodel_nostream HTTP/1.1\r\nHost: " CLOUD_SPEECH_HOST "\r\n"
                 "Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: %s\r\n"
                 "X-Api-Key: %s\r\nX-Api-Request-Id: %s\r\nX-Api-Resource-Id: volc.seedasr.sauc.duration\r\n"
                 "X-Api-Sequence: -1\r\n\r\n", key, api_key, id);
    esp_err_t err = n > 0 && n < sizeof(buf) ? cloud_write(link, buf, n) : ESP_ERR_INVALID_SIZE;
    mbedtls_platform_zeroize(buf, sizeof(buf));
    if (err == ESP_OK) err = read_line(link, buf, sizeof(buf));
    if (err != ESP_OK) return err;
    if (strncmp(buf, "HTTP/1.1 ", 9) || strspn(buf + 9, "0123456789") != 3 ||
        (buf[12] && buf[12] != ' ')) return ESP_ERR_INVALID_RESPONSE;
    int status = atoi(buf + 9);
    if (status != 101) return status == 200 ? ESP_ERR_INVALID_RESPONSE : cloud_status(status);
    bool upgrade = false, connection = false, accept = false;
    for (unsigned i = 0; i < 48; ++i) {
        err = read_line(link, buf, sizeof(buf));
        if (err != ESP_OK) return err;
        if (!*buf) return upgrade && connection && accept ? ESP_OK : ESP_ERR_INVALID_RESPONSE;
        char *value = strchr(buf, ':');
        if (!value) return ESP_ERR_INVALID_RESPONSE;
        *value++ = 0;
        value += strspn(value, " \t");
        size_t end = strlen(value);
        while (end && (value[end-1] == ' ' || value[end-1] == '\t')) value[--end] = 0;
        if (!strcasecmp(buf, "Upgrade")) {
            if (upgrade || strcasecmp(value, "websocket")) return ESP_ERR_INVALID_RESPONSE;
            upgrade = true;
        }
        else if (!strcasecmp(buf, "Connection")) connection |= has_upgrade(value);
        else if (!strcasecmp(buf, "Sec-WebSocket-Accept")) {
            if (accept || strcmp(value, expected)) return ESP_ERR_INVALID_RESPONSE;
            accept = true;
        } else if (!strcasecmp(buf, "Sec-WebSocket-Extensions") || !strcasecmp(buf, "Sec-WebSocket-Protocol")) {
            return ESP_ERR_INVALID_RESPONSE;
        }
    }
    return ESP_ERR_INVALID_SIZE;
}

// Payload belongs to this frame and may be masked in place.
static esp_err_t ws_send(cloud_link_t *link, unsigned opcode, uint8_t *payload, size_t n)
{
    uint8_t header[8] = {0x80 | opcode, 0x80};
    size_t h = 2;
    if (n < 126) header[1] |= n;
    else {
        header[1] |= 126;
        header[h++] = n >> 8;
        header[h++] = n;
    }
    uint8_t *mask = header + h;
    esp_fill_random(mask, 4);
    for (size_t i = 0; i < n; ++i) payload[i] ^= mask[i & 3];
    esp_err_t err = cloud_write(link, header, h + 4);
    return err == ESP_OK ? cloud_write(link, payload, n) : err;
}

static esp_err_t asr_send(cloud_link_t *link, uint8_t *buf, uint8_t type, uint8_t serial, size_t n)
{
    buf[0] = 0x11;
    buf[1] = type;
    buf[2] = serial;
    buf[3] = buf[4] = buf[5] = 0;
    buf[6] = n >> 8;
    buf[7] = n;
    return ws_send(link, 2, buf, n + 8);
}

static uint32_t be32(const uint8_t *p)
{
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (unsigned)p[2] << 8 | p[3];
}

static uint32_t le32(const uint8_t *p)
{
    return (uint32_t)p[3] << 24 | (uint32_t)p[2] << 16 | (unsigned)p[1] << 8 | p[0];
}

static esp_err_t gunzip_json(const uint8_t *p, size_t n, char **json, size_t *size)
{
    if (n < 18 || p[0] != 31 || p[1] != 139 || p[2] != 8 || (p[3] & 0xe0)) return ESP_ERR_INVALID_RESPONSE;
    size_t off = 10, trailer = n - 8;
    if (p[3] & 4) {
        if (trailer - off < 2) return ESP_ERR_INVALID_RESPONSE;
        off += 2 + (p[off] | ((unsigned)p[off+1] << 8));
        if (off > trailer) return ESP_ERR_INVALID_RESPONSE;
    }
    for (unsigned flag = 8; flag <= 16; flag <<= 1) {
        if (!(p[3] & flag)) continue;
        const uint8_t *end = memchr(p + off, 0, trailer - off);
        if (!end) return ESP_ERR_INVALID_RESPONSE;
        off = end - p + 1;
    }
    if (p[3] & 2) {
        if (trailer - off < 2 || (mz_crc32(0, p, off) & 0xffff) != (p[off] | (unsigned)p[off+1] << 8)) {
            return ESP_ERR_INVALID_RESPONSE;
        }
        off += 2;
    }
    size_t expected = le32(p + trailer + 4);
    if (off >= trailer || !expected || expected > ASR_MESSAGE_MAX) return ESP_ERR_INVALID_SIZE;
    char *out = malloc(expected + 1);
    tinfl_decompressor *dec = malloc(sizeof(*dec));
    esp_err_t err = ESP_ERR_NO_MEM;
    if (out && dec) {
        size_t in_size = trailer - off, out_size = expected;
        tinfl_init(dec);
        tinfl_status rc = tinfl_decompress(dec, p + off, &in_size, (uint8_t *)out, (uint8_t *)out,
                                           &out_size, TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF);
        if (rc == TINFL_STATUS_DONE && in_size == trailer - off && out_size == expected &&
            mz_crc32(0, (uint8_t *)out, expected) == le32(p + trailer)) {
            out[expected] = 0;
            *json = out;
            *size = expected;
            out = NULL;
            err = ESP_OK;
        } else err = ESP_ERR_INVALID_RESPONSE;
    }
    if (dec) { mbedtls_platform_zeroize(dec, sizeof(*dec)); free(dec); }
    if (out) { mbedtls_platform_zeroize(out, expected); free(out); }
    return err;
}

static esp_err_t asr_result(uint8_t *buf, size_t n, bool sent_last, char **out)
{
    if (n >= 12 && buf[0] == 0x11 && buf[1] >> 4 == 15) {
        size_t off = 4 + ((buf[1] & 1) ? 4 : 0);
        if (off + 8 <= n && be32(buf+off+4) == n-off-8)
            ESP_LOGW("clock_asr","Provider error code=%lu",(unsigned long)be32(buf+off));
        return ESP_ERR_INVALID_RESPONSE;
    }
    if (n < 8 || buf[0] >> 4 != 1 || (buf[1] >> 4) != 9 || (buf[1] & 15) > 3 ||
        buf[2] >> 4 != 1 || (buf[2] & 15) > 1) return ESP_ERR_INVALID_RESPONSE;
    unsigned flags = buf[1] & 3;
    size_t off = (buf[0] & 15) * 4;
    if (off < 4 || off + ((flags & 1) ? 8 : 4) > n) return ESP_ERR_INVALID_RESPONSE;
    // SeedASR also sends positive sequence numbers on final (0x93) responses.
    if (flags & 1) off += 4;
    size_t size = be32(buf + off);
    off += 4;
    if (size != n - off || ((flags & 2) && !sent_last)) {
        ESP_LOGW("clock_asr","Payload declared=%lu available=%u", (unsigned long)size,(unsigned)(n-off));
        return ESP_ERR_INVALID_RESPONSE;
    }
    if (!size) return (flags & 2) ? ESP_ERR_NOT_FOUND : ESP_OK;
    char *plain = NULL;
    esp_err_t err = ESP_OK;
    if (buf[2] & 1) err = gunzip_json(buf + off, size, &plain, &size);
    if (err != ESP_OK) ESP_LOGW("clock_asr","gzip: %s",esp_err_to_name(err));
    if (err == ESP_OK) {
        buf[n] = 0;
        cJSON *event = cloud_object(plain ? plain : (char *)buf + off, size);
        if (!event || !cloud_code_ok(event)) {
            cJSON *code = cJSON_GetObjectItemCaseSensitive(event,"code");
            ESP_LOGW("clock_asr","JSON valid=%d code=%d",event!=NULL,cJSON_IsNumber(code)?code->valueint:-1);
            err = ESP_ERR_INVALID_RESPONSE;
        } else if (flags & 2) {
            cJSON *result = cJSON_GetObjectItemCaseSensitive(event, "result");
            if (cJSON_IsArray(result)) result = cJSON_GetArrayItem(result, 0);
            cJSON *text = cJSON_GetObjectItemCaseSensitive(result, "text");
            err = !text || cJSON_IsNull(text) ? ESP_ERR_NOT_FOUND : cloud_take_text(text, false, out);
            if (err != ESP_OK) ESP_LOGW("clock_asr","Result text: %s",esp_err_to_name(err));
            else ESP_LOGI("clock_asr","Final transcript accepted");
        }
        cloud_delete_object(event);
    }
    if (plain) { mbedtls_platform_zeroize(plain, size); free(plain); }
    return err;
}

// Consume one binary message, reassembling continuations and answering interleaved pings.
// The first byte can be polled while uploading; no acknowledgement is required per audio chunk.
static esp_err_t ws_receive(cloud_link_t *link, uint8_t first, uint8_t *buf, bool sent_last, char **out)
{
    size_t used = 0;
    bool fragmented = false;
    for (;;) {
        uint8_t b;
        esp_err_t err = read_exact(link, &b, 1);
        if (err != ESP_OK) return err;
        unsigned op = first & 15;
        bool fin = first & 128;
        if ((first & 0x70) || (b & 128)) return ESP_ERR_INVALID_RESPONSE;
        size_t len = b;
        if (op == 8 && fin && len <= 125) {
            uint8_t close[125];
            err = read_exact(link, close, len);
            if (err != ESP_OK) return err;
            ESP_LOGW("clock_asr","WebSocket close=%d", len>=2 ? close[0]*256+close[1] : -1);
            return ESP_ERR_INVALID_RESPONSE;
        }
        if (op >= 8 && (!fin || len >= 126)) return ESP_ERR_INVALID_RESPONSE;
        if (len == 127) return ESP_ERR_INVALID_SIZE;
        if (len == 126) {
            uint8_t ext[2];
            err = read_exact(link, ext, 2);
            if (err != ESP_OK) return err;
            len = ((unsigned)ext[0] << 8) | ext[1];
            if (len < 126) return ESP_ERR_INVALID_RESPONSE;
        }
        if (op == 9 || op == 10) {
            uint8_t ctl[125];
            err = read_exact(link, ctl, len);
            if (err == ESP_OK && op == 9) err = ws_send(link, 10, ctl, len);
            if (err != ESP_OK || !fragmented) return err;
        } else {
            if (op != (fragmented ? 0 : 2) || len > ASR_MESSAGE_MAX - used) return ESP_ERR_INVALID_RESPONSE;
            err = read_exact(link, buf + used, len);
            if (err != ESP_OK) return err;
            used += len;
            if (fin) return asr_result(buf, used, sent_last, out);
            fragmented = true;
        }
        err = read_exact(link, &first, 1);
        if (err != ESP_OK) return err;
    }
}

esp_err_t clock_cloud_asr(const char *key, int fd, size_t pcm, int64_t until, char **out, const char **detail)
{
    cloud_link_t link = {.until = until};
    uint8_t *buf = NULL;
    esp_err_t err = cloud_open(&link, CLOUD_SPEECH_HOST);
    *detail = link.resolved ? "ASR TLS" : "ASR DNS";
    if (err == ESP_OK) {
        *detail = "ASR WebSocket upgrade";
        err = handshake(&link, key);
    }
    if (err == ESP_OK) {
        *detail = "ASR buffer";
        buf = malloc(ASR_MESSAGE_MAX + 1);
        if (!buf) err = ESP_ERR_NO_MEM;
    }
    if (err == ESP_OK) {
        *detail = "ASR metadata";
        memcpy(buf + 8, meta, sizeof(meta) - 1);
        err = asr_send(&link, buf, 0x10, 0x10, sizeof(meta) - 1);
    }
    unsigned responses = 0;
    int64_t send_at = 0;
    while (err == ESP_OK && !*out) {
        *detail = "ASR receive";
        if (esp_timer_get_time() >= until) { err = ESP_ERR_TIMEOUT; break; }
        uint8_t first;
        if (!pcm) err = read_exact(&link, &first, 1);
        else {
            ssize_t rc = esp_tls_conn_read(link.tls, &first, 1);
            if (rc == ESP_TLS_ERR_SSL_WANT_READ || rc == ESP_TLS_ERR_SSL_WANT_WRITE) {
                int64_t now = esp_timer_get_time();
                if (now < send_at) { vTaskDelay(1); continue; }
                send_at = now + 100000;
                size_t block = pcm < AUDIO_BLOCK ? pcm : AUDIO_BLOCK;
                *detail = "ASR TF read";
                if (read(fd, buf + 8, block) != (ssize_t)block) { err = ESP_FAIL; break; }
                pcm -= block;
                *detail = "ASR audio send";
                err = asr_send(&link, buf, pcm ? 0x20 : 0x22, 0, block);
                continue;
            }
            if (rc != 1) {
                ESP_LOGW("clock_asr","TLS read during upload=%d remaining=%u",(int)rc,(unsigned)pcm);
                err = ESP_ERR_INVALID_RESPONSE; break;
            }
        }
        if (++responses > 256) err = ESP_ERR_INVALID_SIZE;
        if (err == ESP_OK) {
            err = ws_receive(&link, first, buf, pcm == 0, out);
            if (err != ESP_OK) ESP_LOGW("clock_asr","WebSocket first=%02x response=%u",first,responses);
        }
    }
    if (err == ESP_OK) {
        uint8_t close_code[] = {3, 232}; // RFC 6455 normal closure (1000).
        ws_send(&link, 8, close_code, sizeof(close_code));
    }
    cloud_close(&link);
    if (buf) { mbedtls_platform_zeroize(buf, ASR_MESSAGE_MAX + 1); free(buf); }
    return err;
}
