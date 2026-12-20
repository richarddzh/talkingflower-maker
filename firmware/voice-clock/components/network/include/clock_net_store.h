#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"

typedef struct {
    uint8_t security, ssid_len, pass_len, utc_offset_hours;
    uint8_t ssid[32], pass[64];
} clock_credential_t;

enum { CLOCK_NET_MAX = 5, CLOCK_WAKE_DEFAULT = 7, CLOCK_SLEEP_DEFAULT = 23, CLOCK_STATIONS = 6 };

typedef struct {
    uint8_t wake, sleep, count;
    clock_credential_t networks[CLOCK_NET_MAX];
    uint8_t station;
} clock_settings_t;

esp_err_t clock_store_load(clock_settings_t *out);
esp_err_t clock_store_save(const clock_settings_t *settings);
