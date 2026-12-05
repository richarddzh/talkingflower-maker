#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

typedef enum { MEDIA_WAV, MEDIA_MP3 } media_format_t;

typedef struct {
    const uint8_t *data;
    size_t size;
} media_fixture_t;

media_fixture_t media_fixture(media_format_t format);
bool media_play(media_format_t format, FILE *file);
