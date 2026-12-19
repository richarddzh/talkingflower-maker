idf_component_register(SRCS "clock_net_store.c" INCLUDE_DIRS "include" EMBED_TXTFILES "setup.html"
                       PRIV_REQUIRES mbedtls esp_hw_support nvs_flash fatfs)
