#pragma once

#include <stddef.h>
#include "esp_err.h"

// STA connected, trusted wall clock, NVS initialized, TF mounted. Supply only
// the WAV committed by this key release. Use separate input/output buffers.
// On success the caller owns the new /tf/TMP/*.WAV; otherwise reply_path is empty.
esp_err_t clock_dialog(const char *input_wav, char *reply_path, size_t capacity);
