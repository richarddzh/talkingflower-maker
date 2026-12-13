#include "clock_cloud.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "mbedtls/platform_util.h"

enum { MAX_AGENT_JSON = 16384 };
typedef struct {
    char *bytes;
    size_t size, cap;
} agent_json_t;

static esp_err_t append_json(void *ctx, const char *chunk, size_t n)
{
    agent_json_t *j = ctx;
    size_t need = j->size + n + 1;
    if (need > MAX_AGENT_JSON + 1) return ESP_ERR_INVALID_SIZE;
    if (need > j->cap) {
        size_t cap = j->cap ? j->cap * 2 : 2048;
        if (cap < need) cap = need;
        if (cap > MAX_AGENT_JSON + 1) cap = MAX_AGENT_JSON + 1;
        char *p = malloc(cap);
        if (!p) return ESP_ERR_NO_MEM;
        if (j->bytes) {
            memcpy(p, j->bytes, j->size);
            mbedtls_platform_zeroize(j->bytes, j->size);
            free(j->bytes);
        }
        j->bytes = p;
        j->cap = cap;
    }
    memcpy(j->bytes + j->size, chunk, n);
    j->size += n;
    j->bytes[j->size] = 0;
    return ESP_OK;
}

static esp_err_t take_answer(agent_json_t *j, char **out)
{
    cJSON *root = j->bytes ? cloud_object(j->bytes, j->size) : NULL;
    if (!root) return ESP_ERR_INVALID_RESPONSE;
    cJSON *code = cJSON_GetObjectItemCaseSensitive(root, "code");
    cJSON *error = cJSON_GetObjectItemCaseSensitive(root, "error");
    cJSON *meta = cJSON_GetObjectItemCaseSensitive(root, "ResponseMetadata");
    cJSON *meta_error = cJSON_GetObjectItemCaseSensitive(meta, "Error");
    cJSON *choices = cJSON_GetObjectItemCaseSensitive(root, "choices");
    cJSON *choice = cJSON_GetArrayItem(choices, 0);
    cJSON *envelope = choices ? choice : root;
    cJSON *reason = cJSON_GetObjectItemCaseSensitive(envelope, "finish_reason");
    cJSON *message = cJSON_GetObjectItemCaseSensitive(envelope, "message");
    cJSON *role = cJSON_GetObjectItemCaseSensitive(message, "role");
    esp_err_t err = ESP_ERR_INVALID_RESPONSE;
    if ((!code || (cJSON_IsNumber(code) && code->valuedouble == 0)) &&
        (!error || cJSON_IsNull(error)) && (!meta_error || cJSON_IsNull(meta_error)) &&
        (!choices || (cJSON_IsArray(choices) && cJSON_IsObject(choice))) &&
        (!reason || (cJSON_IsString(reason) && !strcmp(reason->valuestring, "stop"))) &&
        (!role || (cJSON_IsString(role) && !strcmp(role->valuestring, "assistant")))) {
        err = cloud_take_text(cJSON_GetObjectItemCaseSensitive(message, "content"), true, out);
    }
    cloud_delete_object(root);
    return err;
}

esp_err_t clock_cloud_agent(const char *key, const char *bot_id, const char *text, int64_t until, char **out)
{
    char headers[352];
    char *prompt = cloud_json_quote(text), *bot = cloud_json_quote(bot_id), *body = NULL;
    static const char fmt[] = "{\"bot_id\":%s,\"stream\":false,\"messages\":[{\"role\":\"user\",\"content\":%s}],"
        "\"extension_options\":{\"disable_follow_up\":true,\"disable_citation\":true,\"disable_image_text_mix\":true,"
        "\"disable_baike_highlight\":true,\"disable_text_to_image\":true,\"disable_video_text_mix\":true}}";
    if (prompt && bot && asprintf(&body, fmt, bot, prompt) < 0) body = NULL;
    cloud_free_text(prompt);
    cloud_free_text(bot);
    if (!body) return ESP_ERR_NO_MEM;
    int n = snprintf(headers, sizeof(headers), "Authorization: Bearer %s\r\nServiceName: ask_echo\r\n", key);
    agent_json_t j = {0};
    esp_err_t err = n > 0 && n < sizeof(headers) ?
        cloud_post(CLOUD_AGENT_HOST, "/agent_api/agent/chat/completion", headers, body,
                   until, MAX_AGENT_JSON, append_json, &j) : ESP_ERR_INVALID_SIZE;
    mbedtls_platform_zeroize(headers, sizeof(headers));
    cloud_free_text(body);
    if (err == ESP_OK) err = take_answer(&j, out);
    if (j.bytes) { mbedtls_platform_zeroize(j.bytes, j.size); free(j.bytes); }
    return err;
}
