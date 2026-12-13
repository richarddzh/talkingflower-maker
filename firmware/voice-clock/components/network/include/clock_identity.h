#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <string.h>

#define CLOCK_ID_PREFIX "Flower-"
#define CLOCK_ID_HEX_CHARS 16
#define CLOCK_ID_LENGTH (sizeof(CLOCK_ID_PREFIX) - 1 + CLOCK_ID_HEX_CHARS)

static inline bool clock_identity_valid(const char *id, size_t size_including_nul)
{
    return size_including_nul == CLOCK_ID_LENGTH + 1 && id[CLOCK_ID_LENGTH] == '\0' &&
           !memcmp(id, CLOCK_ID_PREFIX, sizeof(CLOCK_ID_PREFIX) - 1) &&
           strspn(id + sizeof(CLOCK_ID_PREFIX) - 1, "0123456789ABCDEF") == CLOCK_ID_HEX_CHARS;
}
