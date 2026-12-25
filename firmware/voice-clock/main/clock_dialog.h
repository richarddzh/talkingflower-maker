#pragma once

#include <stddef.h>
#include "esp_err.h"

typedef enum { CLOCK_ASK, CLOCK_MUTE, CLOCK_MUSIC, CLOCK_RESYNC, CLOCK_EMPTY } clock_command_t;

// STA connected, trusted wall clock, TF mounted with private CFG/CLOUD.INI. Supply only
// the WAV committed by this key release. Use separate input/output buffers.
// Only a successful CLOCK_ASK returns an owned /tf/TMP/*.WAV. On failure
// reply_path is empty and stage is 1 (setup/ASR, including empty), 2 (Agent), or 3 (TTS).
// CLOCK_MUSIC may return an owned query; free it after selection. NULL means shuffle.
esp_err_t clock_dialog(const char *input_wav, char *reply_path, size_t capacity, unsigned *stage,
                       clock_command_t *command, char **query);
