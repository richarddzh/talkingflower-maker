#pragma once

#include "clock_media.h"

typedef struct music_index music_index_t;

// A NULL index on success means the query was empty; shuffle the directory instead.
esp_err_t music_index_open(const char *path, const char *query, music_index_t **out);
// ESP_ERR_NOT_FOUND marks the end. An empty name skips an unusable entry.
esp_err_t music_index_next(music_index_t *index, char name[CLOCK_SONG_NAME], unsigned *score);
void music_index_close(music_index_t *index);
