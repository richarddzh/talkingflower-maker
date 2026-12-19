#include "clock_cloud.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "esp_log.h"
#include "mbedtls/platform_util.h"

enum { MAX_AGENT_JSON = 16384, MAX_AGENT_FILE = 256*1024 };
static esp_err_t append_json(void *ctx, const char *chunk, size_t n)
{
    return write(*(int *)ctx,chunk,n)==(ssize_t)n ? ESP_OK : ESP_FAIL;
}

static esp_err_t take_answer(const char *bytes, size_t size, char **out)
{
    cJSON *root = cloud_object(bytes, size);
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

// Search responses can contain dozens of references. Keep the array delimiters
// but skip their contents while reading from TF, even across sector boundaries.
static esp_err_t read_answer(int fd, size_t size, char **out)
{
    size_t cap = size < MAX_AGENT_JSON ? size : MAX_AGENT_JSON;
    char *json = malloc(cap + 1);
    if (!json) return ESP_ERR_NO_MEM;
    char block[1024], stack[16];
    size_t used = 0, start = 0, depth = 0;
    bool quoted = false, escaped = false, skip = false;
    esp_err_t err = ESP_ERR_INVALID_RESPONSE;
    while (size) {
        size_t n = size < sizeof(block) ? size : sizeof(block);
        if (read(fd, block, n) != (ssize_t)n) { err = ESP_FAIL; goto done; }
        size -= n;
        for (size_t i = 0; i < n; ++i) {
            char ch = block[i];
            bool emit = !skip;
            if (quoted) {
                if (escaped) escaped = false;
                else if (ch == '\\') escaped = true;
                else if (ch == '"') quoted = false;
            } else if (ch == '"') {
                quoted = true;
                if (depth == 1) start = used;
            } else if (ch == '[' || ch == '{') {
                if (depth == sizeof(stack)) goto done;
                if (depth == 1 && ch == '[') {
                    json[used] = 0;
                    const char *key = json + start;
                    skip = !strncmp(key,"\"references\"",12) || !strncmp(key,"\"search_results\"",16) ||
                           !strncmp(key,"\"thinking_references\"",21) || !strncmp(key,"\"cards\"",7);
                }
                stack[depth++] = ch == '[' ? ']' : '}';
            } else if (ch == ']' || ch == '}') {
                if (!depth || stack[--depth] != ch) goto done;
                if (skip && depth == 1) { skip = false; emit = true; }
            }
            if (emit) {
                if (used >= cap) { err = ESP_ERR_INVALID_SIZE; goto done; }
                json[used++] = ch;
            }
        }
    }
    if (quoted || depth) goto done;
    json[used] = 0;
    err = take_answer(json, used, out);
done:
    ESP_LOGI("clock_agent","Parsed %u bytes: %s",(unsigned)used,esp_err_to_name(err));
    mbedtls_platform_zeroize(block,sizeof(block));
    mbedtls_platform_zeroize(json,used);
    free(json);
    return err;
}

esp_err_t clock_cloud_agent(const char *key, const char *bot_id, char *text, int scratch_fd,
                            int64_t until, char **out)
{
    char headers[352];
    char *prompt = cloud_json_quote(text), *bot = cloud_json_quote(bot_id), *body = NULL;
    cloud_free_text(text);
    static const char fmt[] = "{\"bot_id\":%s,\"stream\":false,\"messages\":[{\"role\":\"user\",\"content\":%s}],"
        "\"extension_options\":{\"disable_follow_up\":true,\"disable_citation\":true,\"disable_image_text_mix\":true,"
        "\"disable_baike_highlight\":true,\"disable_text_to_image\":true,\"disable_video_text_mix\":true}}";
    if (prompt && bot && asprintf(&body, fmt, bot, prompt) < 0) body = NULL;
    cloud_free_text(prompt);
    cloud_free_text(bot);
    if (!body) return ESP_ERR_NO_MEM;
    int n = snprintf(headers, sizeof(headers), "Authorization: Bearer %s\r\nServiceName: ask_echo\r\n", key);
    esp_err_t err = n > 0 && n < sizeof(headers) ?
        cloud_post(CLOUD_AGENT_HOST, "/agent_api/agent/chat/completion", headers, body,
                   until, MAX_AGENT_FILE, append_json, &scratch_fd) : ESP_ERR_INVALID_SIZE;
    mbedtls_platform_zeroize(headers, sizeof(headers));
    cloud_free_text(body);
    if (err != ESP_OK) return err;
    off_t size=lseek(scratch_fd,0,SEEK_CUR);
    if (size<0 || lseek(scratch_fd,0,SEEK_SET)!=0) return ESP_FAIL;
    ESP_LOGI("clock_agent","TF response=%ld bytes",(long)size);
    if (!size || size>MAX_AGENT_FILE) return ESP_ERR_INVALID_SIZE;
    return read_answer(scratch_fd,size,out);
}
