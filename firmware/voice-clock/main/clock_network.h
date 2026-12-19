#pragma once

#include "esp_err.h"

/* Single caller, /tf already mounted. Reading the schedule never starts Wi-Fi.
 * Connect leaves STA up on success. Provision closes the AP before returning:
 * ESP_OK means saved (not connected), ESP_ERR_INVALID_STATE means cancelled. */
void clock_net_hours(unsigned *wake, unsigned *sleep);
// Start association without waiting for DHCP. Finish with connect or cancel with off.
void clock_net_preconnect(void);
esp_err_t clock_net_connect(void);
esp_err_t clock_net_sync_time(void);
esp_err_t clock_net_provision(esp_err_t (*announce)(void));
void clock_net_off(void);
