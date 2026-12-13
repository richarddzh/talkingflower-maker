#pragma once

#include <stdbool.h>
#include "protocomm_security.h"

/* Security 2, patch 1: the original 5.3.1 record layer repeats its GCM IV.
 * This adapter uses IDF's SRP, protobufs and mbedTLS with the patched IV format. */
extern const protocomm_security_t clock_sec2;
bool clock_sec2_valid_verifier(const uint8_t verifier[384]);
