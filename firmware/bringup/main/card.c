#include "board.h"
#include "diagnostics.h"
#include "probe.h"

#include <inttypes.h>
#include <stdio.h>
#include "driver/sdspi_host.h"
#include "esp_attr.h"
#include "esp_random.h"
#include "esp_vfs_fat.h"
#include "sdmmc_cmd.h"

static DMA_ATTR uint8_t sector[512];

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

void card_test(bool write_file)
{
    const spi_bus_config_t bus = {
        .mosi_io_num = PIN_TF_MOSI, .miso_io_num = PIN_TF_MISO, .sclk_io_num = PIN_TF_CLK,
        .quadwp_io_num = -1, .quadhd_io_num = -1, .max_transfer_sz = 4096,
    };
    sdmmc_host_t host = SDSPI_HOST_DEFAULT();
    host.max_freq_khz = 10000;
    sdspi_device_config_t dev = SDSPI_DEVICE_CONFIG_DEFAULT();
    dev.host_id = host.slot;
    dev.gpio_cs = PIN_TF_CS;
    esp_err_t err = spi_bus_initialize(dev.host_id, &bus, SPI_DMA_CH_AUTO);
    if (err != ESP_OK) {
        printf("SD bus init FAILED: %s\n", esp_err_to_name(err));
        return;
    }
    if (write_file) file_probe(&host, &dev);
    else raw_read(host, &dev);
    err = spi_bus_free(dev.host_id);
    if (err != ESP_OK) printf("SD bus release FAILED: %s\n", esp_err_to_name(err));
    ESP_ERROR_CHECK(gpio_set_level(PIN_TF_CS, 1));
    ESP_ERROR_CHECK(gpio_set_direction(PIN_TF_CS, GPIO_MODE_OUTPUT));
}
