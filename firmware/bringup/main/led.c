#include "board.h"
#include "diagnostics.h"

#include <stdio.h>
#include "driver/spi_master.h"
#include "esp_rom_sys.h"

bool board_led_off(void)
{
    const spi_bus_config_t bus = {
        .mosi_io_num = GPIO_NUM_10, .miso_io_num = -1, .sclk_io_num = -1,
        .quadwp_io_num = -1, .quadhd_io_num = -1, .max_transfer_sz = 16,
    };
    const spi_device_interface_config_t dev = {
        .clock_speed_hz = 2400000, .spics_io_num = -1, .queue_size = 1,
    };
    // At 2.4 MHz, 100 encodes one WS2812 zero. Send all 24 GRB bits.
    static const uint8_t black[] = {0x92, 0x49, 0x24, 0x92, 0x49, 0x24, 0x92, 0x49, 0x24};
    spi_transaction_t txn = {.length = sizeof(black) * 8, .tx_buffer = black};
    esp_err_t err = spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_DISABLED);
    if (err == ESP_OK) {
        spi_device_handle_t handle;
        err = spi_bus_add_device(SPI2_HOST, &dev, &handle);
        if (err == ESP_OK) {
            err = spi_device_polling_transmit(handle, &txn);
            esp_err_t remove_err = spi_bus_remove_device(handle);
            if (err == ESP_OK) err = remove_err;
        }
        esp_err_t free_err = spi_bus_free(SPI2_HOST);
        if (err == ESP_OK) err = free_err;
    }
    ESP_ERROR_CHECK(gpio_reset_pin(GPIO_NUM_10));
    ESP_ERROR_CHECK(gpio_set_level(GPIO_NUM_10, 0));
    ESP_ERROR_CHECK(gpio_set_direction(GPIO_NUM_10, GPIO_MODE_OUTPUT));
    esp_rom_delay_us(300);
    printf("LED OFF: %s\n", esp_err_to_name(err));
    return err == ESP_OK;
}
