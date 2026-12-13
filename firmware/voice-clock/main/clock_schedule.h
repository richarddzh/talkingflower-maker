#pragma once

#include <stdbool.h>
#include <stdint.h>
#include <time.h>
#include "esp_err.h"

typedef struct {
    uint8_t last_open, last_tail[17], groups, last_group, used_chat[6], last_chat[6];
    bool last_fix;
} voice_history_t;

time_t clock_next_slot(time_t now);
bool clock_slot_due(time_t now, time_t slot, time_t last);
esp_err_t clock_check_voice_pack(void);
esp_err_t clock_speak_minute(int hour, int minute);
esp_err_t clock_announce(time_t at, bool clicked, bool overlaps_slot, voice_history_t *history);
