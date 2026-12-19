#pragma once

#include <stdbool.h>
#include <stdint.h>
#include <time.h>
#include "esp_err.h"

enum { CHAT_GROUPS=9 };
typedef struct {
    uint8_t last_open, last_tail[17], last_group, last_chat[CHAT_GROUPS];
    uint16_t groups;
    bool last_fix, expanded;
    uint32_t used_chat[CHAT_GROUPS];
} voice_history_t;

time_t clock_next_slot(time_t now, unsigned wake, unsigned sleep);
bool clock_slot_due(time_t now, time_t slot, time_t last);
esp_err_t clock_check_voice_pack(voice_history_t *history);
esp_err_t clock_speak_minute(int hour, int minute);
esp_err_t clock_chat(voice_history_t *history);
esp_err_t clock_announce(time_t at, unsigned sleep, voice_history_t *history);
