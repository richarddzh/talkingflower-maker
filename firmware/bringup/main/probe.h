#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

bool probe_file(const char *path, const uint8_t *payload, size_t size);
