#include "clock_network.h"

#include <string.h>
#include "board.h"
#include "clock_net_store.h"
#include "esp_event.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_netif_sntp.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "esp_wifi_default.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/task.h"
#include "mbedtls/platform_util.h"
#include "nvs_flash.h"

#define IP_UP BIT0
#define IP_DOWN BIT1
#define WIFI_STOPPED BIT2
#define SAVED BIT3
#define CANCELLED BIT4

static bool core_ready, wifi_init, wifi_started;
static esp_netif_t *netif;
static esp_event_handler_instance_t wifi_handler, ip_handler;
static EventGroupHandle_t events;
static int64_t join_deadline;
static bool joining_secure;

static esp_err_t init_core(void)
{
    if (core_ready) return ESP_OK;
    esp_log_level_set("wifi", ESP_LOG_ERROR);
    esp_log_level_set("wpa", ESP_LOG_ERROR);
    esp_err_t err = nvs_flash_init();
    if (err == ESP_OK) err = esp_netif_init();
    if (err != ESP_OK) return err; /* never erase NVS to fix an initialization failure */
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) return err;
    core_ready = true;
    return ESP_OK;
}

static void on_net_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    EventGroupHandle_t g = arg;
    if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *ip = data;
        if (ip->ip_info.ip.addr) {
            xEventGroupClearBits(g, IP_DOWN);
            xEventGroupSetBits(g, IP_UP);
        }
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        xEventGroupClearBits(g, IP_UP);
        xEventGroupSetBits(g, IP_DOWN);
    } else if (base == WIFI_EVENT && (id == WIFI_EVENT_STA_STOP || id == WIFI_EVENT_AP_STOP)) {
        xEventGroupSetBits(g, WIFI_STOPPED);
    }
}

static bool online(void)
{
    esp_netif_ip_info_t info;
    return wifi_started && (xEventGroupGetBits(events) & IP_UP) &&
           esp_netif_get_ip_info(netif, &info) == ESP_OK && info.ip.addr;
}

void clock_net_off(void)
{
    join_deadline = 0;
    if (wifi_started) {
        if (esp_wifi_stop() == ESP_OK && wifi_handler) {
            xEventGroupWaitBits(events, WIFI_STOPPED, pdFALSE, pdFALSE, pdMS_TO_TICKS(1000));
        }
        wifi_started = false;
    }
    if (wifi_handler) esp_event_handler_instance_unregister(WIFI_EVENT, ESP_EVENT_ANY_ID, wifi_handler);
    if (ip_handler) esp_event_handler_instance_unregister(IP_EVENT, IP_EVENT_STA_GOT_IP, ip_handler);
    wifi_handler = ip_handler = NULL;
    if (wifi_init) {
        esp_wifi_deinit();
        wifi_init = false;
    }
    if (netif) {
        esp_netif_destroy_default_wifi(netif);
        netif = NULL;
    }
    if (events) {
        vEventGroupDelete(events);
        events = NULL;
    }
}

static esp_err_t start_wifi(wifi_mode_t mode, wifi_config_t *cfg)
{
    clock_net_off();
    bool ap = mode == WIFI_MODE_AP;
    esp_netif_config_t sta_cfg = ESP_NETIF_DEFAULT_WIFI_STA();
    esp_netif_config_t ap_cfg = ESP_NETIF_DEFAULT_WIFI_AP();
    netif = esp_netif_new(ap ? &ap_cfg : &sta_cfg);
    events = xEventGroupCreate();
    esp_err_t err = (netif && events) ? ESP_OK : ESP_ERR_NO_MEM;
    if (err == ESP_OK) err = ap ? esp_netif_attach_wifi_ap(netif) : esp_netif_attach_wifi_station(netif);
    if (err == ESP_OK) err = ap ? esp_wifi_set_default_wifi_ap_handlers() : esp_wifi_set_default_wifi_sta_handlers();
    wifi_init_config_t icfg = WIFI_INIT_CONFIG_DEFAULT();
    icfg.nvs_enable = 0;
    if (err == ESP_OK) {
        err = esp_wifi_init(&icfg);
        wifi_init = err == ESP_OK;
    }
    if (err == ESP_OK) err = esp_wifi_set_storage(WIFI_STORAGE_RAM);
    if (err == ESP_OK) err = esp_wifi_set_mode(mode);
    if (err == ESP_OK) err = esp_event_handler_instance_register(WIFI_EVENT, ESP_EVENT_ANY_ID,
                                                                 on_net_event, events, &wifi_handler);
    if (err == ESP_OK && !ap) err = esp_event_handler_instance_register(IP_EVENT, IP_EVENT_STA_GOT_IP,
                                                                        on_net_event, events, &ip_handler);
    if (err == ESP_OK) err = esp_wifi_set_config(ap ? WIFI_IF_AP : WIFI_IF_STA, cfg);
    if (err == ESP_OK) {
        err = esp_wifi_start();
        wifi_started = err == ESP_OK;
    }
    return err;
}

static esp_err_t start_join(const clock_credential_t *c)
{
    wifi_config_t cfg = {0};
    memcpy(cfg.sta.ssid, c->ssid, c->ssid_len);
    memcpy(cfg.sta.password, c->pass, c->pass_len);
    cfg.sta.threshold.authmode = c->security ? WIFI_AUTH_WPA2_PSK : WIFI_AUTH_OPEN;
    cfg.sta.sae_pwe_h2e = WPA3_SAE_PWE_BOTH;
    esp_err_t err = start_wifi(WIFI_MODE_STA, &cfg);
    mbedtls_platform_zeroize(&cfg, sizeof(cfg));
    if (err == ESP_OK) err = esp_wifi_connect();
    if (err == ESP_OK) {
        joining_secure = c->security != 0;
        join_deadline = esp_timer_get_time() + 20000000;
    } else clock_net_off();
    return err;
}

static esp_err_t finish_join(void)
{
    int64_t left = join_deadline - esp_timer_get_time();
    join_deadline = 0;
    EventBits_t bits = xEventGroupWaitBits(events, IP_UP | IP_DOWN, pdFALSE, pdFALSE,
                                            left > 0 ? pdMS_TO_TICKS(left / 1000) : 0);
    esp_err_t err = bits & IP_UP ? ESP_OK : bits & IP_DOWN ? ESP_FAIL : ESP_ERR_TIMEOUT;
    if (err == ESP_OK) {
        wifi_ap_record_t ap;
        if (!online() || esp_wifi_sta_get_ap_info(&ap) != ESP_OK) err = ESP_FAIL;
        else if (joining_secure ? !(ap.authmode == WIFI_AUTH_WPA2_PSK || ap.authmode == WIFI_AUTH_WPA_WPA2_PSK ||
                                 ap.authmode == WIFI_AUTH_WPA3_PSK || ap.authmode == WIFI_AUTH_WPA2_WPA3_PSK)
                            : ap.authmode != WIFI_AUTH_OPEN) err = ESP_ERR_NOT_SUPPORTED;
    }
    if (err != ESP_OK) clock_net_off();
    return err;
}

void clock_net_hours(unsigned *wake, unsigned *sleep)
{
    clock_settings_t s = {0};
    bool loaded = nvs_flash_init() == ESP_OK && clock_store_load(&s) == ESP_OK;
    *wake = loaded ? s.wake : CLOCK_WAKE_DEFAULT;
    *sleep = loaded ? s.sleep : CLOCK_SLEEP_DEFAULT;
    mbedtls_platform_zeroize(&s, sizeof(s));
}

void clock_net_preconnect(void)
{
    clock_settings_t s = {0};
    esp_err_t err = init_core();
    if (err == ESP_OK) err = clock_store_load(&s);
    if (err == ESP_OK) err = start_join(&s.networks[0]);
    mbedtls_platform_zeroize(&s, sizeof(s));
    if (err != ESP_OK) ESP_LOGW("clock_net", "Preconnect deferred: %s", esp_err_to_name(err));
}

esp_err_t clock_net_connect(void)
{
    bool started = join_deadline != 0;
    esp_err_t err = started ? finish_join() : init_core();
    if (started && err == ESP_OK) return ESP_OK;
    if (!started && err != ESP_OK) return err;
    clock_settings_t s = {0};
    esp_err_t loaded = clock_store_load(&s);
    if (loaded != ESP_OK) err = loaded;
    else {
        for (unsigned i = started ? 1 : 0; i < s.count; ++i) {
            err = start_join(&s.networks[i]);
            if (err == ESP_OK) err = finish_join();
            if (err == ESP_OK) break;
        }
    }
    mbedtls_platform_zeroize(&s, sizeof(s));
    return err;
}

esp_err_t clock_net_sync_time(void)
{
    if (!online()) return ESP_ERR_INVALID_STATE;
    esp_sntp_config_t config = ESP_NETIF_SNTP_DEFAULT_CONFIG("ntp.aliyun.com");
    esp_err_t err = esp_netif_sntp_init(&config);
    if (err == ESP_OK) {
        err = esp_netif_sntp_sync_wait(pdMS_TO_TICKS(15000));
        esp_netif_sntp_deinit();
    }
    return err;
}

static esp_err_t page(httpd_req_t *req)
{
    extern const char html[] asm("_binary_setup_html_start");
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_sendstr(req, html);
}

static esp_err_t settings(httpd_req_t *req)
{
    const clock_settings_t *s = req->user_ctx;
    uint8_t data[3 + CLOCK_NET_MAX * 34] = {s->wake, s->sleep, s->count};
    size_t n = 3;
    for (unsigned i = 0; i < s->count; ++i) {
        const clock_credential_t *c = &s->networks[i];
        data[n++] = c->security;
        data[n++] = c->ssid_len;
        memcpy(data + n, c->ssid, c->ssid_len);
        n += c->ssid_len;
    }
    httpd_resp_set_type(req, "application/octet-stream");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_send(req, (const char *)data, n);
}

/* Wake, sleep, count; then [mode, SSID length, password length, SSID, password].
 * Modes 2+i preserve the password of saved row i only for an unchanged SSID. */
static bool decode(clock_settings_t *s, const clock_settings_t *old, const uint8_t *data, size_t len)
{
    if (len < 3 || !data[2] || data[2] > CLOCK_NET_MAX) return false;
    s->wake = data[0];
    s->sleep = data[1];
    s->count = data[2];
    size_t n = 3;
    for (unsigned i = 0; i < s->count; ++i) {
        if (len - n < 3) return false;
        clock_credential_t *c = &s->networks[i];
        c->utc_offset_hours = 8;
        c->security = data[n++];
        c->ssid_len = data[n++];
        c->pass_len = data[n++];
        if (c->ssid_len > sizeof(c->ssid) || c->pass_len > sizeof(c->pass) ||
            len - n < c->ssid_len + c->pass_len) return false;
        memcpy(c->ssid, data + n, c->ssid_len);
        n += c->ssid_len;
        memcpy(c->pass, data + n, c->pass_len);
        n += c->pass_len;
        if (c->security >= 2) {
            unsigned index = c->security - 2;
            if (index >= old->count || c->pass_len) return false;
            const clock_credential_t *prev = &old->networks[index];
            if (!prev->security || prev->ssid_len != c->ssid_len ||
                memcmp(prev->ssid, c->ssid, c->ssid_len)) return false;
            *c = *prev;
        }
    }
    return n == len;
}

static esp_err_t submit(httpd_req_t *req)
{
    char type[32];
    if (httpd_req_get_hdr_value_str(req, "Content-Type", type, sizeof(type)) != ESP_OK ||
        strcmp(type, "application/octet-stream") || req->content_len > 3 + CLOCK_NET_MAX * 99 ||
        (xEventGroupGetBits(events) & (SAVED | CANCELLED))) {
        httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "Bad request");
        return ESP_FAIL;
    }
    bool cancel = req->user_ctx == NULL;
    if (!cancel) {
        uint8_t data[3 + CLOCK_NET_MAX * 99];
        size_t n = 0;
        while (n < req->content_len) {
            int got = httpd_req_recv(req, (char *)data + n, req->content_len - n);
            if (got <= 0) {
                mbedtls_platform_zeroize(data, sizeof(data));
                return ESP_FAIL;
            }
            n += got;
        }
        clock_settings_t s = {0};
        esp_err_t err = ESP_ERR_INVALID_ARG;
        if (decode(&s, req->user_ctx, data, n) && !(xEventGroupGetBits(events) & CANCELLED))
            err = clock_store_save(&s);
        mbedtls_platform_zeroize(data, sizeof(data));
        mbedtls_platform_zeroize(&s, sizeof(s));
        if (err == ESP_ERR_INVALID_ARG) return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "Invalid settings");
        if (err != ESP_OK) return httpd_resp_send_500(req);
    }
    esp_err_t result = httpd_resp_sendstr(req, "OK");
    xEventGroupSetBits(events, cancel ? CANCELLED : SAVED);
    return result;
}

static void wait_for_setup(void)
{
    int64_t pressed_at = -1;
    while (!(xEventGroupWaitBits(events, SAVED | CANCELLED, pdFALSE, pdFALSE, pdMS_TO_TICKS(50)) &
             (SAVED | CANCELLED))) {
        int64_t now = esp_timer_get_time();
        if (gpio_get_level(PIN_KEY)) {
            if (pressed_at >= 0 && now - pressed_at >= 650000) {
                xEventGroupSetBits(events, CANCELLED);
                return;
            }
            pressed_at = -1;
        } else if (pressed_at < 0) pressed_at = now;
    }
    vTaskDelay(pdMS_TO_TICKS(350)); /* allow the browser to receive the response */
}

esp_err_t clock_net_provision(esp_err_t (*announce)(void))
{
    clock_net_off();
    esp_err_t err = init_core();
    if (err != ESP_OK) return err;
    clock_settings_t s = {0};
    err = clock_store_load(&s);
    if (err == ESP_ERR_NOT_FOUND) {
        s = (clock_settings_t){ .wake = CLOCK_WAKE_DEFAULT, .sleep = CLOCK_SLEEP_DEFAULT };
        err = ESP_OK;
    }
    wifi_config_t cfg = { .ap = {
        .ssid = "Flower", .channel = 1, .authmode = WIFI_AUTH_OPEN, .max_connection = 1,
    }};
    if (err == ESP_OK) err = start_wifi(WIFI_MODE_AP, &cfg);
    httpd_config_t config = HTTPD_DEFAULT_CONFIG();
    config.stack_size = 10240;
    config.lru_purge_enable = true;
    config.recv_wait_timeout = 3;
    httpd_handle_t server = NULL;
    if (err == ESP_OK) err = httpd_start(&server, &config);
    if (err == ESP_OK) {
        const httpd_uri_t routes[] = {
            { .uri = "/", .method = HTTP_GET, .handler = page },
            { .uri = "/settings", .method = HTTP_GET, .handler = settings, .user_ctx = &s },
            { .uri = "/settings", .method = HTTP_POST, .handler = submit, .user_ctx = &s },
            { .uri = "/cancel", .method = HTTP_POST, .handler = submit },
        };
        for (unsigned i = 0; i < sizeof(routes) / sizeof(routes[0]) && err == ESP_OK; ++i)
            err = httpd_register_uri_handler(server, &routes[i]);
        if (err == ESP_OK) {
            err = announce();
            if (err == ESP_ERR_NOT_FINISHED) err = ESP_OK;
            if (err == ESP_OK) wait_for_setup();
        }
        httpd_stop(server);
        if (err == ESP_OK && !(xEventGroupGetBits(events) & SAVED)) err = ESP_ERR_INVALID_STATE;
    }
    clock_net_off();
    mbedtls_platform_zeroize(&s, sizeof(s));
    return err;
}
