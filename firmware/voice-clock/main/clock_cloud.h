#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_tls.h"
#include "cJSON.h"

#define CLOUD_SPEECH_HOST "openspeech.bytedance.com"
#define CLOUD_AGENT_HOST "open.feedcoopapi.com"
enum { CLOUD_TRANSCRIPT_BYTES = 2048, CLOUD_ANSWER_CHARS = 300, CLOUD_MAX_PCM = 120 * 16000 * 2 };
typedef struct {
    esp_tls_t *tls;
    int64_t until;
    bool resolved;
} cloud_link_t;

int64_t cloud_deadline(int64_t turn_end, int stage_ms);
void cloud_uuid(char id[37]);
esp_err_t cloud_status(int status);
esp_err_t cloud_open(cloud_link_t *link, const char *host);
void cloud_close(cloud_link_t *link);
esp_err_t cloud_write(cloud_link_t *link, const void *buf, size_t size);
esp_err_t cloud_read(cloud_link_t *link, void *buf, size_t size, size_t *got);

typedef esp_err_t (*cloud_sink_t)(void *ctx, const char *chunk, size_t size);
esp_err_t cloud_post(const char *host, const char *path, const char *headers,
                     const char *body, int64_t until, size_t limit, cloud_sink_t sink, void *ctx);
cJSON *cloud_object(const char *json, size_t size); // size excludes the terminator
void cloud_delete_object(cJSON *json);
bool cloud_code_ok(cJSON *json);
char *cloud_json_quote(const char *s);
void cloud_free_text(char *s);
esp_err_t cloud_take_text(cJSON *field, bool answer, char **out);
esp_err_t clock_cloud_asr(const char *key, int fd, size_t pcm, int64_t until, char **out, const char **detail);
// Both calls consume the TF text buffer before allocating TLS resources.
esp_err_t clock_cloud_agent(const char *key, const char *bot_id, char *text, int scratch_fd,
                           int64_t until, char **out);
esp_err_t clock_cloud_tts(const char *key, char *text, int fd, int64_t until, size_t *pcm);
