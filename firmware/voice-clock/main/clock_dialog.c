#include "clock_dialog.h"

#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "esp_crt_bundle.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "mbedtls/platform_util.h"
#include "nvs.h"
#include "../../bringup/main/key_wav.h"

#if !CONFIG_MBEDTLS_CERTIFICATE_BUNDLE || !CONFIG_MBEDTLS_HAVE_TIME_DATE
#error "Cloud dialog requires a trusted CA bundle and certificate expiry checking"
#endif

#define TMP_DIR "/tf/TMP/"
#define ROUTE "/v1/dialog"
#define TOKEN_CHARS 43
enum { CHUNK = 2048, MAX_CAPTURE_PCM = 320000, MAX_REPLY_PCM = 960000, TURN_MS = 85000 };

static bool capture_name(const char *path)
{
    const char prefix[] = TMP_DIR "IN";
    if (!path || strncmp(path, prefix, sizeof(prefix) - 1)) return false;
    const char *hex = path + sizeof(prefix) - 1;
    return strspn(hex, "0123456789ABCDEF") == 6 && !strcmp(hex + 6, ".WAV");
}

static bool valid_wav(const wav_header_t *header, int64_t length, int max_pcm)
{
    if (length <= (int)sizeof(*header) || length > (int)sizeof(*header) + max_pcm ||
        (length & 1)) return false;
    wav_header_t expected = mic_wav_header((length - sizeof(*header)) / 2);
    return !memcmp(header, &expected, sizeof(expected));
}

static esp_err_t read_settings(char *url, size_t url_size, char *bearer)
{
    nvs_handle_t nvs;
    esp_err_t err = nvs_open("flower_dialog", NVS_READONLY, &nvs);
    if (err != ESP_OK) return err;
    size_t n = url_size - strlen(ROUTE);
    err = nvs_get_str(nvs, "origin", url, &n);
    size_t token_size = TOKEN_CHARS + 1;
    memcpy(bearer, "Bearer ", 7);
    if (err == ESP_OK) err = nvs_get_str(nvs, "token", bearer + 7, &token_size);
    nvs_close(nvs);
    if (err != ESP_OK) return err;
    if (strncmp(url, "https://", 8) || !url[8] || token_size != TOKEN_CHARS + 1) {
        return ESP_ERR_INVALID_ARG;
    }
    for (const char *p = url + 8; *p; ++p) {
        if (!isalnum((unsigned char)*p) && !strchr(".-:", *p)) return ESP_ERR_INVALID_ARG;
    }
    for (const char *p = bearer + 7; *p; ++p) {
        if (!isalnum((unsigned char)*p) && *p != '-' && *p != '_') return ESP_ERR_INVALID_ARG;
    }
    strcat(url, ROUTE);
    return ESP_OK;
}

static esp_err_t set_deadline(esp_http_client_handle_t http, int64_t until, int stage_ms)
{
    int64_t ms = (until - esp_timer_get_time()) / 1000;
    if (ms <= 0) return ESP_ERR_TIMEOUT;
    return esp_http_client_set_timeout_ms(http, ms < stage_ms ? (int)ms : stage_ms);
}

static esp_err_t upload(esp_http_client_handle_t http, int fd, int length, char *buf, int64_t until)
{
    while (length > 0) {
        int n = length < CHUNK ? length : CHUNK;
        if (read(fd, buf, n) != n) return ESP_FAIL;
        for (int offset = 0; offset < n;) {
            esp_err_t err = set_deadline(http, until, 8000);
            if (err != ESP_OK) return err;
            int sent = esp_http_client_write(http, buf + offset, n - offset);
            if (sent <= 0) return ESP_FAIL;
            offset += sent;
        }
        length -= n;
    }
    return ESP_OK;
}

static esp_err_t receive_reply(esp_http_client_handle_t http, int fd, char *buf, int64_t until)
{
    esp_err_t err = set_deadline(http, until, TURN_MS);
    if (err != ESP_OK) return err;
    int64_t length = esp_http_client_fetch_headers(http);
    if (length == -ESP_ERR_HTTP_EAGAIN) return ESP_ERR_TIMEOUT;
    if (length < 0) return ESP_FAIL;
    switch (esp_http_client_get_status_code(http)) {
    case 200: break;
    case 401: case 403: return ESP_ERR_NOT_ALLOWED;
    case 422: return ESP_ERR_NOT_FOUND; // No final transcript
    case 429: return ESP_ERR_NOT_FINISHED; // Rate/quota limited; never retry the turn
    case 408: case 504: return ESP_ERR_TIMEOUT;
    default: return ESP_ERR_INVALID_RESPONSE;
    }
    if (length <= (int)sizeof(wav_header_t) || length > MAX_REPLY_PCM + (int)sizeof(wav_header_t) ||
        esp_http_client_is_chunked_response(http)) return ESP_ERR_INVALID_SIZE;
    wav_header_t header;
    size_t done = 0;
    while (done < (size_t)length) {
        err = set_deadline(http, until, 5000);
        if (err != ESP_OK) return err;
        size_t left = (size_t)length - done;
        int n = esp_http_client_read(http, buf, left < CHUNK ? (int)left : CHUNK);
        if (n <= 0) return n == -ESP_ERR_HTTP_EAGAIN ? ESP_ERR_TIMEOUT : ESP_ERR_INVALID_RESPONSE;
        if (done < sizeof(header)) {
            size_t need = sizeof(header) - done;
            memcpy((char *)&header + done, buf, (size_t)n < need ? (size_t)n : need);
            if (done + n >= sizeof(header) && !valid_wav(&header, length, MAX_REPLY_PCM)) {
                return ESP_ERR_INVALID_RESPONSE;
            }
        }
        if (write(fd, buf, n) != n) return ESP_FAIL;
        done += n;
    }
    if (!esp_http_client_is_complete_data_received(http)) return ESP_ERR_INVALID_RESPONSE;
    return fsync(fd) == 0 ? ESP_OK : ESP_FAIL;
}

esp_err_t clock_dialog(const char *input_wav, char *reply_path, size_t capacity)
{
    char name[sizeof(TMP_DIR "R0000000.WAV")];
    if (!reply_path || !capacity) return ESP_ERR_INVALID_ARG;
    reply_path[0] = '\0';
    if (capacity < sizeof(name) || !capture_name(input_wav)) return ESP_ERR_INVALID_ARG;
    if (time(NULL) < 1704067200) return ESP_ERR_INVALID_STATE;
    char url[256], bearer[7 + TOKEN_CHARS + 1] = {0};
    esp_err_t err = read_settings(url, sizeof(url), bearer);
    esp_http_client_handle_t http = NULL;
    int in = -1, out = -1;
    char *buf = NULL;
    if (err != ESP_OK) goto end;
    err = ESP_FAIL;
    in = open(input_wav, O_RDONLY);
    if (in < 0) goto end;
    off_t length = lseek(in, 0, SEEK_END);
    wav_header_t header;
    if (lseek(in, 0, SEEK_SET) != 0 || read(in, &header, sizeof(header)) != sizeof(header) ||
        !valid_wav(&header, length, MAX_CAPTURE_PCM) || lseek(in, 0, SEEK_SET) != 0) goto end;
    for (int i = 0; i < 16; ++i) {
        snprintf(name, sizeof(name), TMP_DIR "R%07" PRIX32 ".WAV", esp_random() & UINT32_C(0xfffffff));
        out = open(name, O_CREAT | O_EXCL | O_WRONLY, 0600);
        if (out >= 0) break;
        if (errno != EEXIST) goto end;
    }
    if (out < 0) goto end;
    buf = malloc(CHUNK);
    if (!buf) { err = ESP_ERR_NO_MEM; goto end; }
    esp_http_client_config_t config = {
        .url = url, .method = HTTP_METHOD_POST, .timeout_ms = 10000,
        .crt_bundle_attach = esp_crt_bundle_attach, .transport_type = HTTP_TRANSPORT_OVER_SSL,
        .disable_auto_redirect = true, .max_authorization_retries = -1,
        .buffer_size = CHUNK, .buffer_size_tx = 1024,
    };
    // IDF debug logging for this tag includes complete outbound HTTP headers.
    esp_log_level_set("HTTP_CLIENT", ESP_LOG_WARN);
    http = esp_http_client_init(&config);
    if (!http) { err = ESP_ERR_NO_MEM; goto end; }
    int64_t until = esp_timer_get_time() + TURN_MS * INT64_C(1000);
    err = esp_http_client_set_header(http, "Authorization", bearer);
    if (err == ESP_OK) err = esp_http_client_set_header(http, "Content-Type", "audio/wav");
    if (err == ESP_OK) err = esp_http_client_open(http, (int)length);
    if (err == ESP_OK) err = upload(http, in, (int)length, buf, until);
    if (close(in) < 0 && err == ESP_OK) err = ESP_FAIL;
    in = -1;
    if (err == ESP_OK) err = receive_reply(http, out, buf, until);
end:
    if (http) esp_http_client_cleanup(http);
    mbedtls_platform_zeroize(bearer, sizeof(bearer));
    free(buf);
    if (in >= 0) close(in);
    if (out >= 0) {
        if (close(out) != 0 && err == ESP_OK) err = ESP_FAIL;
        if (err == ESP_OK) memcpy(reply_path, name, sizeof(name));
        else unlink(name);
    }
    return err;
}
