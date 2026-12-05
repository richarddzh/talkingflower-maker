#pragma once

#include <stdbool.h>

void audio_idle(void);
void audio_set_gain(bool high_gain);
void audio_measure(bool voice);
bool audio_play(bool recording);
void card_test(bool write_file);
