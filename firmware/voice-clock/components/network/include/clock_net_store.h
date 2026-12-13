#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"

#define CLOCK_FACTORY_NS "flower"

typedef struct {
    uint8_t security, ssid_len, pass_len, utc_offset_hours;
    uint8_t ssid[32], pass[64];
} clock_credential_t;

bool clock_credential_valid(const clock_credential_t *c);
esp_err_t clock_factory_blob(const char *name, void *out, size_t size);
esp_err_t clock_store_load(clock_credential_t *c);
esp_err_t clock_store_save(const clock_credential_t *c);
