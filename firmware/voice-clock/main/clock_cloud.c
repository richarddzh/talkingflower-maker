#include "clock_cloud.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "esp_crt_bundle.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "http_parser.h"
#include "lwip/dns.h"
#include "lwip/tcpip.h"
#include "mbedtls/platform_util.h"

#if !CONFIG_MBEDTLS_CERTIFICATE_BUNDLE || !CONFIG_MBEDTLS_HAVE_TIME_DATE
#error "Cloud speech requires verified TLS and certificate expiry checks"
#endif

int64_t cloud_deadline(int64_t turn_end, int stage_ms)
{
    int64_t end = esp_timer_get_time() + stage_ms * INT64_C(1000);
    return end < turn_end ? end : turn_end;
}

void cloud_uuid(char id[37])
{
    uint8_t bytes[16];
    esp_fill_random(bytes, sizeof(bytes));
    bytes[6] = (bytes[6] & 15) | 0x40;
    bytes[8] = (bytes[8] & 63) | 0x80;
    static const char hex[] = "0123456789abcdef";
    char *p = id;
    for (int i = 0; i < 16; ++i) {
        if (i == 4 || i == 6 || i == 8 || i == 10) *p++ = '-';
        *p++ = hex[bytes[i] >> 4];
        *p++ = hex[bytes[i] & 15];
    }
    *p = 0;
}

esp_err_t cloud_status(int status)
{
    if (status != 200) ESP_LOGW("clock_cloud","HTTP status=%d",status);
    switch (status) {
    case 200: return ESP_OK;
    case 401: case 403: return ESP_ERR_NOT_ALLOWED;
    case 429: return ESP_ERR_NOT_FINISHED;
    case 408: case 504: return ESP_ERR_TIMEOUT;
    default: return ESP_ERR_INVALID_RESPONSE;
    }
}

// ESP-TLS resolves names synchronously even in its async connect API. Resolve
// on lwIP's thread first so a DNS outage cannot keep the radio up past the turn.
// Callbacks may outlive a timeout, so neither slot points at a caller's stack.
typedef struct {
    const char *host;
    ip4_addr_t ip;
    enum { DNS_IDLE, DNS_WAIT, DNS_OK, DNS_FAILED } state;
} dns_slot_t;
static dns_slot_t dns_slots[] = {{.host = CLOUD_SPEECH_HOST}, {.host = CLOUD_AGENT_HOST}};
static portMUX_TYPE dns_lock = portMUX_INITIALIZER_UNLOCKED;

static void dns_complete(const char *name, const ip_addr_t *ip, void *arg)
{
    dns_slot_t *slot = arg;
    portENTER_CRITICAL(&dns_lock);
    if (ip && IP_IS_V4(ip)) {
        slot->ip = *ip_2_ip4(ip);
        slot->state = DNS_OK;
    } else slot->state = DNS_FAILED;
    portEXIT_CRITICAL(&dns_lock);
}

static void dns_start(void *arg)
{
    dns_slot_t *slot = arg;
    ip_addr_t ip;
    err_t rc = dns_gethostbyname(slot->host, &ip, dns_complete, slot);
    if (rc != ERR_INPROGRESS) dns_complete(slot->host, rc == ERR_OK ? &ip : NULL, slot);
}

static esp_err_t resolve(const char *host, char addr[16], int64_t end)
{
    dns_slot_t *slot = NULL;
    for (size_t i = 0; i < sizeof(dns_slots)/sizeof(*dns_slots); ++i) {
        if (!strcmp(host, dns_slots[i].host)) slot = &dns_slots[i];
    }
    if (!slot) return ESP_ERR_INVALID_ARG;
    portENTER_CRITICAL(&dns_lock);
    bool start = slot->state != DNS_WAIT;
    slot->state = DNS_WAIT;
    portEXIT_CRITICAL(&dns_lock);
    if (start && tcpip_try_callback(dns_start, slot) != ERR_OK) {
        dns_complete(host, NULL, slot);
        return ESP_FAIL;
    }
    while (esp_timer_get_time() < end) {
        portENTER_CRITICAL(&dns_lock);
        int state = slot->state;
        ip4_addr_t ip = slot->ip;
        portEXIT_CRITICAL(&dns_lock);
        if (state == DNS_OK) return ip4addr_ntoa_r(&ip, addr, 16) ? ESP_OK : ESP_FAIL;
        if (state == DNS_FAILED) return ESP_FAIL;
        vTaskDelay(1);
    }
    return ESP_ERR_TIMEOUT;
}

esp_err_t cloud_open(cloud_link_t *link, const char *host)
{
    int64_t end = cloud_deadline(link->until, 10000);
    if (esp_timer_get_time() >= end) return ESP_ERR_TIMEOUT;
    char addr[16];
    esp_err_t err = resolve(host, addr, end);
    if (err != ESP_OK) return err;
    link->resolved = true;
    int64_t left = end - esp_timer_get_time();
    if (left <= 0) return ESP_ERR_TIMEOUT;
    link->tls = esp_tls_init();
    if (!link->tls) return ESP_ERR_NO_MEM;
    // Nonblocking TLS keeps sends, reads and partial responses on the same absolute deadline.
    esp_tls_cfg_t cfg = {.crt_bundle_attach = esp_crt_bundle_attach, .non_block = true,
                         .common_name = host, .timeout_ms = (int)(left / 1000) + 1};
    while (esp_timer_get_time() < end) {
        int rc = esp_tls_conn_new_async(addr, strlen(addr), 443, &cfg, link->tls);
        if (rc == 1) return ESP_OK;
        if (rc < 0) {
            esp_tls_error_handle_t handle;
            if (esp_tls_get_error_handle(link->tls, &handle) == ESP_OK && handle) {
                int code = 0, flags = 0;
                esp_err_t cause = esp_tls_get_and_clear_last_error(handle, &code, &flags);
                ESP_LOGW("clock_cloud", "TLS connect: %s code=%d flags=%d", esp_err_to_name(cause), code, flags);
            }
            return ESP_FAIL;
        }
        vTaskDelay(1);
    }
    return ESP_ERR_TIMEOUT;
}

void cloud_close(cloud_link_t *link)
{
    if (link->tls) esp_tls_conn_destroy(link->tls);
    link->tls = NULL;
}

esp_err_t cloud_write(cloud_link_t *link, const void *buf, size_t size)
{
    const uint8_t *p = buf;
    while (size) {
        if (esp_timer_get_time() >= link->until) return ESP_ERR_TIMEOUT;
        // Keep each SSL write within one outgoing TLS record on this C3.
        ssize_t n = esp_tls_conn_write(link->tls, p, size > 2048 ? 2048 : size);
        if (n == ESP_TLS_ERR_SSL_WANT_READ || n == ESP_TLS_ERR_SSL_WANT_WRITE) { vTaskDelay(1); continue; }
        if (n <= 0) return ESP_FAIL;
        p += n;
        size -= n;
    }
    return ESP_OK;
}

esp_err_t cloud_read(cloud_link_t *link, void *buf, size_t size, size_t *got)
{
    while (esp_timer_get_time() < link->until) {
        ssize_t n = esp_tls_conn_read(link->tls, buf, size);
        if (n == ESP_TLS_ERR_SSL_WANT_READ || n == ESP_TLS_ERR_SSL_WANT_WRITE) { vTaskDelay(1); continue; }
        if (n <= 0) {
            ESP_LOGW("clock_cloud","TLS read=%d",(int)n);
            return ESP_ERR_INVALID_RESPONSE;
        }
        *got = n;
        return ESP_OK;
    }
    return ESP_ERR_TIMEOUT;
}

typedef struct {
    cloud_sink_t sink;
    void *ctx;
    size_t left;
    esp_err_t err;
    bool done;
} response_t;

static int headers_done(http_parser *p)
{
    response_t *r = p->data;
    r->err = cloud_status(p->status_code);
    ESP_LOGI("clock_cloud","HTTP status=%u chunked=%d length=%lld", (unsigned)p->status_code,
             !!(p->flags & F_CHUNKED), (long long)p->content_length);
    if (r->err == ESP_OK && !(p->flags & F_CHUNKED) && p->content_length > r->left) {
        // No close-delimited replies: require an authoritative HTTP message boundary.
        r->err = ESP_ERR_INVALID_SIZE;
    }
    return r->err == ESP_OK ? 0 : -1;
}

static int body_piece(http_parser *p, const char *bytes, size_t n)
{
    response_t *r = p->data;
    if (n > r->left) r->err = ESP_ERR_INVALID_SIZE;
    else {
        r->left -= n;
        r->err = r->sink(r->ctx, bytes, n);
    }
    return r->err == ESP_OK ? 0 : -1;
}

static int message_done(http_parser *p)
{
    ((response_t *)p->data)->done = true;
    http_parser_pause(p, 1);
    return 0;
}

esp_err_t cloud_post(const char *host, const char *path, const char *headers,
                     const char *body, int64_t until, size_t limit, cloud_sink_t sink, void *ctx)
{
    cloud_link_t link = {.until = until};
    char buf[1024];
    size_t length = strlen(body);
    int n = snprintf(buf, sizeof(buf), "POST %s HTTP/1.1\r\nHost: %s\r\n"
                     "Content-Type: application/json\r\nAccept: application/json\r\n"
                     "Accept-Encoding: identity\r\nConnection: close\r\nContent-Length: %u\r\n%s\r\n",
                     path, host, (unsigned)length, headers);
    esp_err_t err = n > 0 && n < sizeof(buf) ? cloud_open(&link, host) : ESP_ERR_INVALID_SIZE;
    if (err == ESP_OK) err = cloud_write(&link, buf, n);
    mbedtls_platform_zeroize(buf, sizeof(buf));
    if (err == ESP_OK) err = cloud_write(&link, body, length);
    response_t res = {.sink = sink, .ctx = ctx, .left = limit};
    http_parser p = {0};
    http_parser_init(&p, HTTP_RESPONSE);
    p.data = &res;
    static const http_parser_settings settings = {
        .on_headers_complete = headers_done, .on_body = body_piece, .on_message_complete = message_done
    };
    while (err == ESP_OK && !res.done) {
        size_t got;
        err = cloud_read(&link, buf, sizeof(buf), &got);
        if (err != ESP_OK) break;
        size_t used = http_parser_execute(&p, &settings, buf, got);
        if (res.err != ESP_OK) err = res.err;
        else if (used != got || HTTP_PARSER_ERRNO(&p) != (res.done ? HPE_PAUSED : HPE_OK)) {
            err = ESP_ERR_INVALID_RESPONSE;
        }
    }
    cloud_close(&link);
    mbedtls_platform_zeroize(buf, sizeof(buf));
    return err;
}

cJSON *cloud_object(const char *json, size_t size)
{
    // cJSON parses recursively. Bound nesting/node count before allocating the tree.
    unsigned depth = 0, items = 0;
    bool quoted = false;
    for (size_t i = 0; i < size; ++i) {
        char ch = json[i];
        if ((unsigned char)ch < 32 && (quoted || (ch != '\n' && ch != '\t' && ch != '\r'))) return NULL;
        if (quoted && ch == '\\') {
            if (++i == size || !json[i] || (size - i >= 5 && !memcmp(json + i, "u0000", 5))) return NULL;
        } else if (ch == '"') quoted = !quoted;
        else if (!quoted && (ch == '{' || ch == '[')) {
            if (++depth > 12 || ++items > 256) return NULL;
        } else if (!quoted && (ch == '}' || ch == ']')) {
            if (!depth) return NULL;
            --depth;
        } else if (!quoted && ch == ',' && ++items > 256) return NULL;
    }
    if (quoted || depth || json[size]) return NULL;
    cJSON *root = cJSON_ParseWithLengthOpts(json, size + 1, NULL, true);
    if (cJSON_IsObject(root)) return root;
    cloud_delete_object(root);
    return NULL;
}

static void wipe_values(cJSON *node)
{
    for (; node; node = node->next) {
        if (node->valuestring) mbedtls_platform_zeroize(node->valuestring, strlen(node->valuestring));
        if (node->child) wipe_values(node->child);
    }
}

void cloud_delete_object(cJSON *json)
{
    wipe_values(json);
    cJSON_Delete(json);
}

bool cloud_code_ok(cJSON *json)
{
    cJSON *code = cJSON_GetObjectItemCaseSensitive(json, "code");
    return !code || (cJSON_IsNumber(code) && (code->valuedouble == 0 || code->valuedouble == 20000000));
}

char *cloud_json_quote(const char *s)
{
    cJSON *ref = cJSON_CreateStringReference(s);
    char *quoted = ref ? cJSON_PrintUnformatted(ref) : NULL;
    cJSON_Delete(ref);
    return quoted;
}

void cloud_free_text(char *s)
{
    if (s) {
        mbedtls_platform_zeroize(s, strlen(s));
        free(s);
    }
}

esp_err_t cloud_take_text(cJSON *field, bool answer, char **out)
{
    if (!cJSON_IsString(field)) return ESP_ERR_INVALID_RESPONSE;
    const unsigned char *p = (const unsigned char *)field->valuestring;
    while (*p && *p <= 32) ++p;
    size_t n = strlen((const char *)p);
    while (n && p[n - 1] <= 32) --n;
    if (!n) return answer ? ESP_ERR_INVALID_RESPONSE : ESP_ERR_NOT_FOUND;
    if (!answer && n > CLOUD_TRANSCRIPT_BYTES) return ESP_ERR_INVALID_SIZE;
    size_t end = 0, chars = 0, sentence = 0;
    while (end < n && (!answer || chars < CLOUD_ANSWER_CHARS)) {
        unsigned c = p[end], count = c < 0x80 ? 1 : c < 0xc2 ? 0 : c < 0xe0 ? 2 :
                                     c < 0xf0 ? 3 : c < 0xf5 ? 4 : 0;
        if (!count || count > n - end) return ESP_ERR_INVALID_RESPONSE;
        for (unsigned j = 1; j < count; ++j) if ((p[end+j] & 0xc0) != 0x80) return ESP_ERR_INVALID_RESPONSE;
        if ((c == 0xe0 && p[end+1] < 0xa0) || (c == 0xed && p[end+1] >= 0xa0) ||
            (c == 0xf0 && p[end+1] < 0x90) || (c == 0xf4 && p[end+1] >= 0x90)) return ESP_ERR_INVALID_RESPONSE;
        end += count;
        ++chars;
        if (answer && (c == '!' || c == '?' || c == '\n' ||
            (count == 3 && (!memcmp(p+end-3,"。",3) || !memcmp(p+end-3,"！",3) ||
                            !memcmp(p+end-3,"？",3))))) sentence = end;
    }
    if (end < n && sentence && sentence >= end/2) end = sentence;
    *out = strndup((const char *)p, end);
    return *out ? ESP_OK : ESP_ERR_NO_MEM;
}
