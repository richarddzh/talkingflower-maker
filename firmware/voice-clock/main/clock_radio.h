#pragma once

#include <stdint.h>
#include "esp_err.h"

typedef struct clock_radio clock_radio_t;
typedef struct {
    const int16_t *pcm;
    unsigned frames, channels, rate;
} radio_frame_t;

esp_err_t clock_radio_open(clock_radio_t **radio);
// Polling returns zero frames while buffering. PCM is valid until the next poll.
esp_err_t clock_radio_poll(clock_radio_t *radio, radio_frame_t *frame);
void clock_radio_close(clock_radio_t *radio);
