#pragma once

#include "driver/gpio.h"
#include "sdkconfig.h"

#if !CONFIG_IDF_TARGET_ESP32C3 || !CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG || CONFIG_ESP_CONSOLE_UART
#error "Flower requires ESP32-C3 with native USB Serial/JTAG as primary console (GPIO20/21 are TF)."
#endif

#define PIN_KEY     GPIO_NUM_0
#define PIN_AMP_SD  GPIO_NUM_1
#define PIN_AMP_GAIN GPIO_NUM_2
#define PIN_TF_CLK  GPIO_NUM_3
#define PIN_TF_MOSI GPIO_NUM_21
#define PIN_TF_MISO GPIO_NUM_20
#define PIN_BCLK    GPIO_NUM_4
#define PIN_WS      GPIO_NUM_5
#define PIN_AMP_DIN GPIO_NUM_6
#define PIN_MIC_SD  GPIO_NUM_7
#define PIN_TF_CS   GPIO_NUM_8
