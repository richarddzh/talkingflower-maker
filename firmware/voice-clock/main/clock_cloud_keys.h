#pragma once

#include "esp_err.h"

typedef struct {
    char asr_key[256], agent_key[256], bot_id[128], tts_key[256];
} clock_cloud_keys_t;

// Reads only the user's private TF config. No side effects or key logging.
esp_err_t clock_cloud_keys_load(clock_cloud_keys_t *out);
