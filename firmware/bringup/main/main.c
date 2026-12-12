#include "board.h"
#include "diagnostics.h"

#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#include "esp_chip_info.h"
#include "esp_flash.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static uint32_t boot_id;
static const char *awaiting_hearing;

static const char *reset_name(esp_reset_reason_t reason)
{
    switch (reason) {
    case ESP_RST_POWERON: return "power-on";
    case ESP_RST_EXT: return "external";
    case ESP_RST_SW: return "software";
    case ESP_RST_PANIC: return "panic";
    case ESP_RST_INT_WDT: return "interrupt watchdog";
    case ESP_RST_TASK_WDT: return "task watchdog";
    case ESP_RST_WDT: return "watchdog";
    case ESP_RST_DEEPSLEEP: return "deep sleep";
    case ESP_RST_BROWNOUT: return "brownout";
    case ESP_RST_USB: return "USB";
    case ESP_RST_JTAG: return "JTAG";
    default: return "other/unknown";
    }
}

static void info(void)
{
    esp_chip_info_t chip;
    esp_chip_info(&chip);
    esp_reset_reason_t reason = esp_reset_reason();
    printf("BOARD (expected): Talking Flower / Waveshare ESP32-C3-Zero-M; build target=%s IDF=%s\n",
           CONFIG_IDF_TARGET, esp_get_idf_version());
    printf("CHIP: %s rev=%u.%02u cores=%u Wi-Fi=%d BLE=%d (chip flags only; radios off)\n",
           chip.model == CHIP_ESP32C3 ? "ESP32-C3" : "UNEXPECTED",
           chip.revision / 100, chip.revision % 100, chip.cores,
           !!(chip.features & CHIP_FEATURE_WIFI_BGN), !!(chip.features & CHIP_FEATURE_BLE));
    printf("BOOT: id=%08" PRIx32 " uptime_ms=%" PRId64 " reset=%s (%d) heap=%" PRIu32 "\n",
           boot_id, esp_timer_get_time() / 1000, reset_name(reason), (int)reason,
           esp_get_free_heap_size());
    uint32_t id, size;
    esp_err_t err = esp_flash_read_id(NULL, &id);
    if (err == ESP_OK) printf("FLASH: JEDEC id=%06" PRIx32 "\n", id);
    else printf("FLASH ID: %s\n", esp_err_to_name(err));
    err = esp_flash_get_physical_size(NULL, &size);
    if (err == ESP_OK) printf("FLASH: detected bytes=%" PRIu32 " (no flash write test)\n", size);
    else printf("FLASH size: %s\n", esp_err_to_name(err));
    printf("ESP32-C3 native USB Serial/JTAG; KEY GPIO0 now %s\n",
           gpio_get_level(PIN_KEY) ? "released/high" : "pressed/low");
    printf("Carrier GPIO: amp SD=%d GAIN=%d DIN=%d, TF CS=%d MOSI=%d MISO=%d\n",
           PIN_AMP_SD, PIN_AMP_GAIN, PIN_AMP_DIN, PIN_TF_CS, PIN_TF_MOSI, PIN_TF_MISO);
}

static void key_test(void)
{
    int stable = gpio_get_level(PIN_KEY);
    bool armed = stable != 0, pressed = false;
    printf("KEY: initially %s. Release, press, then release within 10 seconds.\n",
           stable ? "HIGH" : "LOW");
    int candidate = stable, same = 0;
    int64_t end = esp_timer_get_time() + 10000000;
    while (esp_timer_get_time() < end) {
        vTaskDelay(pdMS_TO_TICKS(10));
        int now = gpio_get_level(PIN_KEY);
        if (now != candidate) { candidate = now; same = 1; }
        else if (same < 4) ++same;
        if (same < 4 || candidate == stable) continue;
        stable = candidate;
        puts(stable ? "KEY: RELEASE (1)" : "KEY: PRESS (0)");
        if (stable && pressed) {
            puts("KEY: complete press/release observed");
            return;
        }
        if (stable) armed = true;
        else if (armed) pressed = true;
    }
    puts("KEY: timeout, no complete cycle (check SW1/GND/IO0)");
}

static void help(void)
{
    puts("Commands: info | key | sdread | sdwrite | mic quiet | mic voice | gain 9 | gain 12 | tone | play | heard | notheard | help");
    puts("Media: wav | mp3 | tf wav | tf mp3 | led off | sdtrace. 'tf wav/mp3' tests a NEW temporary file.");
    puts("Recording: tf record (keep new WAV) | tf play NAME.WAV (read only)");
    puts("Push-to-talk test: key wav (repeat until idle 'q'; uses new WAVs on TF)");
    puts("Bench: key wav test (timed key, real mic/card) | tf listen NAME.WAV (measure acoustic replay)");
    puts("Acoustic check: mic tones (left mic measures silence, 500 Hz and 1000 Hz; no TF needed)");
}

static void dispatch(const char *cmd)
{
    if (!strcmp(cmd, "heard") || !strcmp(cmd, "notheard")) {
        if (awaiting_hearing) {
            printf("OPERATOR report, %s: %s\n", awaiting_hearing, cmd);
            awaiting_hearing = NULL;
        } else puts("No TX awaiting operator confirmation.");
        return;
    }
    if (!strcmp(cmd, "help")) help();
    else if (!strcmp(cmd, "info")) info();
    else if (!strcmp(cmd, "led off")) board_led_off();
    else if (!strcmp(cmd, "key")) key_test();
    else if (!strcmp(cmd, "key wav")) {
        awaiting_hearing = NULL;
        card_key_wav();
    }
    else if (!strcmp(cmd, "key wav test")) card_key_wav_test();
    else if (!strncmp(cmd, "tf listen ", 10)) card_listen_wav(cmd + 10);
    else if (!strcmp(cmd, "sdread")) card_test(false);
    else if (!strcmp(cmd, "sdtrace") || !strcmp(cmd, "sdtrace legacy")) card_trace(!strcmp(cmd, "sdtrace legacy"));
    else if (!strcmp(cmd, "sdwrite")) card_test(true);
    else if (!strcmp(cmd, "tf record")) {
        awaiting_hearing = NULL;
        card_record();
    }
    else if (!strncmp(cmd, "tf play ", 8)) {
        awaiting_hearing = card_play_wav(cmd + 8) ? "named TF WAV" : NULL;
    }
    else if (!strcmp(cmd, "wav") || !strcmp(cmd, "mp3") || !strcmp(cmd, "tf wav") || !strcmp(cmd, "tf mp3")) {
        bool tf = !strncmp(cmd, "tf ", 3);
        media_format_t format = !strcmp(cmd + (tf ? 3 : 0), "mp3") ? MEDIA_MP3 : MEDIA_WAV;
        bool ok = tf ? card_media_test(format) : media_play(format, NULL);
        awaiting_hearing = ok ? (tf ? (format == MEDIA_MP3 ? "TF MP3" : "TF WAV")
                                   : (format == MEDIA_MP3 ? "flash MP3" : "flash WAV")) : NULL;
    }
    else if (!strcmp(cmd, "mic quiet")) audio_measure(false);
    else if (!strcmp(cmd, "mic tones")) audio_check_tones();
    else if (!strcmp(cmd, "mic voice")) audio_measure(true);
    else if (!strcmp(cmd, "gain 9") || !strcmp(cmd, "gain 12")) {
        bool high_gain = !strcmp(cmd, "gain 12");
        audio_set_gain(high_gain);
        puts(high_gain ? "GAIN: pulled low (12 dB)" : "GAIN: high impedance (9 dB)");
    }
    else if (!strcmp(cmd, "play") || !strcmp(cmd, "tone")) {
        bool play = !strcmp(cmd, "play");
        awaiting_hearing = audio_play(play) ? (play ? "recorded words" : "500 Hz tone") : NULL;
    } else puts("Unknown command (type help).");
}

void app_main(void)
{
    ESP_ERROR_CHECK(gpio_set_level(PIN_TF_CS, 1));
    ESP_ERROR_CHECK(gpio_set_direction(PIN_TF_CS, GPIO_MODE_OUTPUT));
    audio_idle();
    audio_set_gain(false);
    const gpio_config_t key_cfg = {
        .pin_bit_mask = 1ULL << PIN_KEY, .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&key_cfg));
    usb_serial_jtag_driver_config_t usb = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    usb.tx_buffer_size = 2048;
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&usb));
    usb_serial_jtag_vfs_use_driver();
    setvbuf(stdout, NULL, _IONBF, 0);
    board_led_off();
    boot_id = esp_random();
    info();
    help();
    char line[48], c;
    size_t n = 0;
    bool reject = false, previous_cr = false;
    printf("flower> ");
    for (;;) {
        if (usb_serial_jtag_read_bytes(&c, 1, portMAX_DELAY) != 1) continue;
        if (c == '\n' && previous_cr) { previous_cr = false; continue; }
        previous_cr = c == '\r';
        if (c == '\r' || c == '\n') {
            putchar('\n');
            line[n] = 0;
            if (reject) puts("Invalid/overlong line; ignored.");
            else if (n) dispatch(line);
            n = 0;
            reject = false;
            printf("flower> ");
        } else if (c == '\b' || c == 127) {
            if (n) { --n; printf("\b \b"); }
        } else if (c >= ' ' && c <= '~' && n < sizeof(line) - 1) {
            line[n++] = c;
            putchar(c);
        } else {
            reject = true; // Never execute a truncated/invalid destructive command.
        }
    }
}
