#pragma once

#include "esp_err.h"

/* Single caller, /tf already mounted. Neither connect nor sync opens a BLE window.
 * Network infrastructure and NVS are initialized lazily and NVS is never erased.
 * Both successful connect paths leave STA up for the caller. Always call off
 * before sleep. The cold-power sync-once policy belongs to the RTC scheduler. */
esp_err_t clock_net_connect(void);
esp_err_t clock_net_sync_time(void);
esp_err_t clock_net_number(unsigned *number);
esp_err_t clock_net_provision(unsigned number);
void clock_net_off(void);
