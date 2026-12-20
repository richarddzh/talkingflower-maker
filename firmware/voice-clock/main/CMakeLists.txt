idf_component_register(SRCS "main.c" "clock_schedule.c" "clock_media.c" "clock_network.c" "clock_dialog.c"
                       "clock_cloud_keys.c" "clock_cloud.c" "clock_asr.c" "clock_agent.c" "clock_tts.c"
                       "clock_radio.c" "../../bringup/main/led.c"
    INCLUDE_DIRS "." PRIV_INCLUDE_DIRS "../../bringup/main" "${CMAKE_CURRENT_BINARY_DIR}"
    PRIV_REQUIRES esp_driver_gpio esp_driver_i2s esp_driver_sdspi esp_driver_spi esp_driver_usb_serial_jtag
                  fatfs sdmmc esp_timer esp_hw_support nvs_flash esp_wifi esp_netif esp_event
                  esp_http_server esp_http_client network lwip esp-tls http_parser mbedtls json esp_rom)
option(FLOWER_USB_MENU_KEYS "Accept USB key gestures in the setup menu for bench testing" OFF)
if(FLOWER_USB_MENU_KEYS)
    target_compile_definitions(${COMPONENT_LIB} PRIVATE FLOWER_USB_MENU_KEYS=1)
endif()
idf_build_get_property(idf_python PYTHON)
set(catalog "${CMAKE_CURRENT_BINARY_DIR}/voice_catalog.inc")
set(voice_manifest "${CMAKE_CURRENT_LIST_DIR}/../../../assets/voice-clock/recordings.csv")
set(FLOWER_PACK_ROOT "${CMAKE_CURRENT_LIST_DIR}/../../../scripts/local/S_yOMisdm22" CACHE PATH
    "Root of the verified S_yOMisdm22 card pack (contains VOICE)")
add_custom_command(OUTPUT "${catalog}"
    COMMAND "${idf_python}" "${CMAKE_CURRENT_LIST_DIR}/make_catalog.py"
            "${voice_manifest}" "${catalog}" "${FLOWER_PACK_ROOT}"
    DEPENDS "make_catalog.py" "${voice_manifest}" "../../../assets/voice-clock/chat-extra.csv"
            "../../../scripts/check_recordings.py" "../../../docs/voice-clock/recording-script.md"
            "${FLOWER_PACK_ROOT}/VOICE/INDEX.JSN"
            "${FLOWER_PACK_ROOT}/VOICE/SYS/CARDERR.WAV" VERBATIM)
add_custom_target(flower_voice_catalog DEPENDS "${catalog}")
if(NOT EXISTS "${FLOWER_PACK_ROOT}/VOICE/SYS/CARDERR.WAV")
    message(FATAL_ERROR "Extract the card audio pack first or set FLOWER_PACK_ROOT; missing VOICE/SYS/CARDERR.WAV")
endif()
configure_file("${FLOWER_PACK_ROOT}/VOICE/SYS/CARDERR.WAV" "${CMAKE_CURRENT_BINARY_DIR}/card_error.wav" COPYONLY)
target_add_binary_data(${COMPONENT_LIB} "${CMAKE_CURRENT_BINARY_DIR}/card_error.wav" BINARY)
add_dependencies(${COMPONENT_LIB} flower_voice_catalog)
