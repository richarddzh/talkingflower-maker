#include "clock_cloud_keys.h"
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "mbedtls/platform_util.h"

esp_err_t clock_cloud_keys_load(clock_cloud_keys_t *out)
{
    if (!out) return ESP_ERR_INVALID_ARG;
    memset(out, 0, sizeof(*out));
    FILE *f = fopen("/tf/CFG/CLOUD.INI", "rb");
    if (!f) return errno == ENOENT ? ESP_ERR_NOT_FOUND : ESP_FAIL;
    struct field { const char *name; char *value; size_t capacity; } fields[] = {
        {"asr_key", out->asr_key, sizeof(out->asr_key)}, {"agent_key", out->agent_key, sizeof(out->agent_key)},
        {"bot_id", out->bot_id, sizeof(out->bot_id)}, {"tts_key", out->tts_key, sizeof(out->tts_key)},
    };
    char line[320];
    unsigned seen = 0, lines = 0;
    esp_err_t err = ESP_OK;
    while (fgets(line, sizeof(line), f)) {
        size_t len = strlen(line);
        if (++lines > 32 || (len && line[len-1] != '\n' && !feof(f))) { err = ESP_ERR_INVALID_SIZE; break; }
        line[strcspn(line, "\r\n")] = 0;
        if (!line[0] || line[0] == '#') continue;
        char *sep = strchr(line, '=');
        if (!sep) { err = ESP_ERR_INVALID_RESPONSE; break; }
        *sep++ = 0;
        size_t n = strlen(sep);
        unsigned i = 0;
        for (; i < 4 && strcmp(line, fields[i].name); ++i) {}
        if (i == 4 || (seen & (1u << i)) || !n || n >= fields[i].capacity) { err = ESP_ERR_INVALID_RESPONSE; break; }
        for (size_t j = 0; j < n; ++j) {
            if ((unsigned char)sep[j] < 33 || (unsigned char)sep[j] > 126) { err = ESP_ERR_INVALID_ARG; break; }
        }
        if (err != ESP_OK) break;
        memcpy(fields[i].value, sep, n+1);
        seen |= 1u << i;
    }
    if (ferror(f)) err = ESP_FAIL;
    if (fclose(f)) err = ESP_FAIL;
    if (err == ESP_OK && seen != 15) err = ESP_ERR_INVALID_STATE;
    mbedtls_platform_zeroize(line, sizeof(line));
    if (err != ESP_OK) mbedtls_platform_zeroize(out, sizeof(*out));
    return err;
}
