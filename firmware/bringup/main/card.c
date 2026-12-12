#include "board.h"
#include "diagnostics.h"
#include "key_wav.h"
#include "probe.h"

#include <inttypes.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>
#include "driver/sdspi_host.h"
#include "esp_attr.h"
#include "esp_random.h"
#include "esp_rom_sys.h"
#include "esp_vfs_fat.h"
#include "sdmmc_cmd.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static DMA_ATTR uint8_t sector[512];

static unsigned trace_count;
static bool trace_legacy;

static esp_err_t trace_transaction(int slot, sdmmc_command_t *cmd)
{
    if (cmd->opcode == 0) {
        esp_err_t speed = sdspi_host_set_card_clk(slot, 200);
        if (speed != ESP_OK) return speed;
    }
    if (trace_legacy && cmd->opcode == 41) {
        cmd->arg &= ~(UINT32_C(1) << 30);
        vTaskDelay(pdMS_TO_TICKS(40));
    }
    esp_err_t err = sdspi_host_do_transaction(slot, cmd);
    if (trace_count++ < 36) {
        printf("SD CMD%u arg=%08" PRIx32 " status=%s response=%08" PRIx32 " cmd_error=%s\n",
               (unsigned)cmd->opcode, cmd->arg, esp_err_to_name(err), cmd->response[0], esp_err_to_name(cmd->error));
    }
    return err;
}

static void raw_read(sdmmc_host_t host, const sdspi_device_config_t *dev)
{
    sdspi_dev_handle_t handle;
    esp_err_t err = sdspi_host_init();
    if (err == ESP_OK) err = sdspi_host_init_device(dev, &handle);
    if (err != ESP_OK) {
        printf("SD SPI setup: %s\n", esp_err_to_name(err));
        return;
    }

    host.slot = handle;
    sdmmc_card_t card;
    err = sdmmc_card_init(&host, &card);
    if (err == ESP_OK) {
        sdmmc_card_print_info(stdout, &card);
        err = card.csd.sector_size == sizeof(sector)
              ? sdmmc_read_sectors(&card, sector, 0, 1) : ESP_ERR_NOT_SUPPORTED;
        printf("SD READ: sector 0 (contents not printed): %s\n", esp_err_to_name(err));
    } else {
        printf("SD card init FAILED: %s (seat/orientation/power/SPI)\n", esp_err_to_name(err));
    }
    err = sdspi_host_remove_device(handle);
    if (err != ESP_OK) printf("SD device detach: %s\n", esp_err_to_name(err));
}

static void file_probe(const sdmmc_host_t *host, const sdspi_device_config_t *dev)
{
    sdmmc_card_t *card;
    const esp_vfs_fat_sdmmc_mount_config_t opts = {
        .max_files = 1, .format_if_mount_failed = false, .disk_status_check_enable = true,
    };
    esp_err_t err = esp_vfs_fat_sdspi_mount("/tf", host, dev, &opts, &card);
    if (err != ESP_OK) {
        printf("SD FAT mount FAILED: %s (try sdread; no format)\n", esp_err_to_name(err));
        return;
    }
    char path[32];
    snprintf(path, sizeof(path), "/tf/TF%06" PRIX32 ".TMP", esp_random() & UINT32_C(0xFFFFFF));
    esp_fill_random(sector, sizeof(sector));
    bool ok = probe_file(path, sector, sizeof(sector));
    err = esp_vfs_fat_sdcard_unmount("/tf", card);
    printf("SD WRITE: probe=%s, unmount=%s\n", ok ? "OK" : "FAILED", esp_err_to_name(err));
}

typedef enum { RAW_READ, RAW_TRACE, FILE_PROBE, FIXTURE, RECORD, PLAY_FILE, LISTEN_FILE, KEY_RECORD, KEY_TEST } card_op_t;

static bool store_media(media_format_t format, bool recording)
{
    media_fixture_t sample;
    if (recording) {
        if (!audio_record_wav(&sample)) return false;
    } else {
        sample = media_fixture(format);
    }
    char path[24];
    snprintf(path, sizeof(path), "/tf/%s%06" PRIX32 ".%s", recording ? "RC" : "TF",
             esp_random() & UINT32_C(0xFFFFFF), format == MEDIA_MP3 ? "MP3" : "WAV");
    int fd = open(path, O_WRONLY | O_CREAT | O_EXCL, 0600);
    bool ok = false;
    if (fd < 0) {
        perror("SD MEDIA exclusive create");
    } else {
        printf("SD MEDIA created: %s\n", path);
        ok = true;
        for (size_t i = 0; ok && i < sample.size;) {
            size_t n = sample.size - i < sizeof(sector) ? sample.size - i : sizeof(sector);
            ok = write(fd, sample.data + i, n) == (ssize_t)n;
            i += n;
        }
        if (ok) ok = fsync(fd) == 0;
        if (close(fd) != 0) ok = false;
        FILE *file = ok ? fopen(path, "rb") : NULL;
        if (!file) ok = false;
        if (file) {
            for (size_t i = 0; ok && i < sample.size;) {
                size_t n = sample.size - i < sizeof(sector) ? sample.size - i : sizeof(sector);
                ok = fread(sector, 1, n, file) == n && !memcmp(sector, sample.data + i, n);
                i += n;
            }
            if (ok) ok = fgetc(file) == EOF && !ferror(file);
            bool verified = ok;
            if (ok) {
                printf("SD MEDIA verified: %u bytes\n", (unsigned)sample.size);
                if (!recording) ok = fseek(file, 0, SEEK_SET) == 0 && media_play(format, file);
            }
            if (fclose(file) != 0) verified = ok = false;
            if (verified && recording) {
                printf("SD RECORD verified: %s (%u bytes); keeping file\n", path, (unsigned)sample.size);
            } else if (verified && unlink(path) == 0) {
                printf("SD MEDIA removed: %s\n", path);
            } else {
                ok = false;
            }
        }
        if (!ok) printf("SD MEDIA failure; if retained, inspect %s on the original card\n", path);
    }
    return ok;
}

static bool play_path(const char *path, bool listen)
{
    FILE *file = fopen(path, "rb");
    if (!file) { perror("SD PLAY open"); return false; }
    printf("SD PLAY opened: %s\n", path);
    bool ok = listen ? audio_listen_wav(file) : media_play(MEDIA_WAV, file);
    return fclose(file) == 0 && ok;
}

static bool mounted_media(const sdmmc_host_t *host, const sdspi_device_config_t *dev,
                          card_op_t op, media_format_t format, const char *name)
{
    sdmmc_card_t *card;
    const esp_vfs_fat_sdmmc_mount_config_t opts = {
        .max_files = 1, .format_if_mount_failed = false, .disk_status_check_enable = true,
    };
    bool test = op == KEY_TEST, key_mode = op == KEY_RECORD || test;
    unsigned takes = 0;
    if (test) op = KEY_RECORD;
    char path[24];
    if (name) snprintf(path, sizeof(path), "/tf/%s", name);
    for (;;) {
        esp_err_t err = esp_vfs_fat_sdspi_mount("/tf", host, dev, &opts, &card);
        if (err != ESP_OK) {
            printf("SD MEDIA mount FAILED: %s (no format)\n", esp_err_to_name(err));
            return false;
        }
        bool ok;
        key_wav_result_t take = KEY_WAV_EXIT;
        if (op == KEY_RECORD) {
            snprintf(path, sizeof(path), "/tf/RC%06" PRIX32 ".WAV", esp_random() & UINT32_C(0xFFFFFF));
            unsigned timed_ms = !test ? 0 : takes++ == 0 ? 120 : 2000;
            take = key_wav_take(path, timed_ms);
            ok = take != KEY_WAV_ERROR;
        } else if (op == PLAY_FILE || op == LISTEN_FILE) ok = play_path(path, op == LISTEN_FILE);
        else ok = store_media(format, op == RECORD);
        err = esp_vfs_fat_sdcard_unmount("/tf", card);
        printf("SD MEDIA: %s; unmount=%s\n", ok && err == ESP_OK ? "OK" : "FAILED", esp_err_to_name(err));
        if (!ok || err != ESP_OK) return false;
        if (!key_mode || (op == KEY_RECORD && take == KEY_WAV_EXIT)) return true;
        if (test && takes == 2 && op == PLAY_FILE) return true;
        op = take == KEY_WAV_KEEP ? PLAY_FILE : KEY_RECORD;
    }
}

static bool run_card(card_op_t op, media_format_t format, const char *name)
{
    const spi_bus_config_t bus = {
        .mosi_io_num = PIN_TF_MOSI, .miso_io_num = PIN_TF_MISO, .sclk_io_num = PIN_TF_CLK,
        .quadwp_io_num = -1, .quadhd_io_num = -1, .max_transfer_sz = 4096,
    };
    sdmmc_host_t host = SDSPI_HOST_DEFAULT();
    host.max_freq_khz = 4000;
    if (op == RAW_TRACE) {
        trace_count = 0;
        host.do_transaction = trace_transaction;
    }
    sdspi_device_config_t dev = SDSPI_DEVICE_CONFIG_DEFAULT();
    dev.host_id = host.slot;
    dev.gpio_cs = PIN_TF_CS;
    esp_err_t err = spi_bus_initialize(dev.host_id, &bus, SPI_DMA_CH_AUTO);
    if (err != ESP_OK) {
        printf("SD bus init FAILED: %s\n", esp_err_to_name(err));
        return false;
    }
    ESP_ERROR_CHECK(gpio_set_pull_mode(PIN_TF_MISO, GPIO_PULLUP_ONLY));
    ESP_ERROR_CHECK(gpio_set_pull_mode(PIN_TF_CS, GPIO_PULLUP_ONLY));
    esp_rom_delay_us(5000);
    bool ok = true;
    if (op == RAW_READ || op == RAW_TRACE) raw_read(host, &dev);
    else if (op == FILE_PROBE) file_probe(&host, &dev);
    else ok = mounted_media(&host, &dev, op, format, name);
    err = spi_bus_free(dev.host_id);
    if (err != ESP_OK) printf("SD bus release FAILED: %s\n", esp_err_to_name(err));
    ESP_ERROR_CHECK(gpio_set_level(PIN_TF_CS, 1));
    ESP_ERROR_CHECK(gpio_set_direction(PIN_TF_CS, GPIO_MODE_OUTPUT));
    return ok && err == ESP_OK;
}

void card_test(bool write_file)
{
    run_card(write_file ? FILE_PROBE : RAW_READ, MEDIA_WAV, NULL);
}

void card_trace(bool legacy)
{
    trace_legacy = legacy;
    run_card(RAW_TRACE, MEDIA_WAV, NULL);
}

bool card_media_test(media_format_t format)
{
    return run_card(FIXTURE, format, NULL);
}

bool card_record(void)
{
    return run_card(RECORD, MEDIA_WAV, NULL);
}

void card_key_wav(void)
{
    run_card(KEY_RECORD, MEDIA_WAV, NULL);
}

void card_key_wav_test(void)
{
    run_card(KEY_TEST, MEDIA_WAV, NULL);
}

static bool named_wav(card_op_t op, const char *name)
{
    size_t n = strspn(name, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-");
    if (n == 0 || n > 8 || strcasecmp(name + n, ".wav") != 0) {
        puts("SD PLAY: expected a root filename, 1-8 letters/digits/_/- plus .WAV");
        return false;
    }
    return run_card(op, MEDIA_WAV, name);
}

bool card_play_wav(const char *name)
{
    return named_wav(PLAY_FILE, name);
}

bool card_listen_wav(const char *name)
{
    return named_wav(LISTEN_FILE, name);
}
