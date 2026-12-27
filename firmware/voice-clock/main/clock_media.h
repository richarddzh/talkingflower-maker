#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <time.h>
#include "esp_err.h"

enum { CLOCK_RECORD_SECONDS = 30 };

// Single controller/owner. Mount once per transaction, unmount before sleep.
esp_err_t clock_card_mount(void);
esp_err_t clock_card_unmount(void);
void clock_audio_idle(void);
esp_err_t clock_detect_mic(bool *present);
esp_err_t clock_key_gesture(bool already_pressed, bool *held, time_t *released, bool setup_menu,
                            bool *over_two_seconds);
enum { CLOCK_SONG_NAME = 256 };
// Consume the stop press; hand off a distinct press during playback cleanup.
esp_err_t clock_play_music(char last_song[CLOCK_SONG_NAME], const char *query, bool *pressed_again);

// A debounced key interrupts card playback (ESP_ERR_NOT_FINISHED), never the buffered FIX clip.
esp_err_t clock_play_wav(const char *absolute_path);
esp_err_t clock_play_reply(const char *absolute_path, int64_t released_us);
// A valid header commits the choice: never retry another clip after that point.
esp_err_t clock_play_candidate(const char *absolute_path, bool *valid);
esp_err_t clock_probe_wav(const char *absolute_path);
esp_err_t clock_play_wav_buffer(const void *wav, size_t bytes);

// Call immediately on wake/press; if not mounted yet, a long press mounts /tf on demand.
// The caller owns a returned /tf/TMP/*.WAV and unmounts the card after the transaction.
// A quiet long press returns ESP_ERR_NOT_FOUND. At the limit the caller waits for release.
esp_err_t clock_record_key(char *path, size_t capacity, bool *long_press, time_t *released_at,
                           int64_t *released_us, bool *two_seconds);
