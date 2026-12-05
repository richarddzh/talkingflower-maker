#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "media.h"

void audio_idle(void);
void audio_set_gain(bool high_gain);
void audio_measure(bool voice);
bool audio_play(bool recording);
void card_test(bool write_file);
void card_trace(bool legacy);
bool card_media_test(media_format_t format);
bool audio_pcm_start(unsigned rate);
bool audio_pcm_write(const int16_t *pcm, size_t frames, unsigned channels);
bool audio_pcm_finish(bool drain);
bool board_led_off(void);
