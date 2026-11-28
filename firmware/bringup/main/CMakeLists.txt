idf_component_register(SRCS "main.c" "audio.c" "levels.c" "card.c" "probe.c"
                       INCLUDE_DIRS "."
                       PRIV_REQUIRES esp_driver_gpio esp_driver_i2s esp_driver_sdspi
                                     esp_driver_spi esp_driver_usb_serial_jtag fatfs
                                     sdmmc spi_flash esp_timer)
