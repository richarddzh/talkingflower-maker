#pragma once

#include <stddef.h>
#include "esp_err.h"

// STA connected, trusted wall clock, TF mounted with private CFG/CLOUD.INI. Supply only
// the WAV committed by this key release. Use separate input/output buffers.
// On success the caller owns the new /tf/TMP/*.WAV and stage is 0. On failure
// reply_path is empty and stage is 1 (setup/ASR, including empty), 2 (Agent), or 3 (TTS).
esp_err_t clock_dialog(const char *input_wav, char *reply_path, size_t capacity, unsigned *stage);
