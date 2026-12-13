idf_component_register(SRCS "clock_sec2.c" "clock_net_store.c" INCLUDE_DIRS "include"
                       REQUIRES protocomm PRIV_REQUIRES protobuf-c mbedtls esp_hw_support nvs_flash fatfs)
