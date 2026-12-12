set(FLOWER_MEDIA_DIR "${CMAKE_CURRENT_LIST_DIR}/fixtures" CACHE PATH "Directory containing speaker.wav and speaker.mp3")
idf_component_register(SRCS "main.c" "audio.c" "levels.c" "card.c" "key_wav.c" "probe.c" "media.c" "led.c"
                       INCLUDE_DIRS "."
                       PRIV_INCLUDE_DIRS "../third_party/minimp3"
                       EMBED_FILES "${FLOWER_MEDIA_DIR}/speaker.wav" "${FLOWER_MEDIA_DIR}/speaker.mp3"
                       PRIV_REQUIRES esp_driver_gpio esp_driver_i2s esp_driver_sdspi
                                     esp_driver_spi esp_driver_usb_serial_jtag fatfs
                                     sdmmc spi_flash esp_timer)
