#include "clock_network.h"

#include <stdlib.h>
#include <string.h>
#include "clock_identity.h"
#include "clock_net_store.h"
#include "clock_sec2.h"
#include "esp_event.h"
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
#include "nvs.h"
#include "nvs_flash.h"
#include "protocomm_ble.h"

#if !CONFIG_BT_NIMBLE_ENABLED || !CONFIG_ESP_PROTOCOMM_SUPPORT_SECURITY_VERSION_2 || CONFIG_ESP_PROTOCOMM_KEEP_BLE_ON_AFTER_BLE_STOP
#error "Voice Clock requires NimBLE, Security 2, and BLE shutdown on transport stop"
#endif
_Static_assert(CLOCK_ID_LENGTH + 1 <= sizeof(((protocomm_ble_config_t *)0)->device_name),
               "factory identity must fit protocomm advertising name");

#define IP_UP BIT0
#define IP_DOWN BIT1
#define STA_STOPPED BIT2
#define MS_US(ms) ((int64_t)(ms) * 1000)

static bool core_ready, wifi_init, wifi_started;
static esp_netif_t *sta;
static esp_event_handler_instance_t wifi_handler, ip_handler;
static EventGroupHandle_t events;

static esp_err_t init_core(void)
{
    if (core_ready) return ESP_OK;
    /* IDF's debug-level SRP dump includes ephemeral secret material. */
    esp_log_level_set("srp6a", ESP_LOG_NONE);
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
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_STOP) {
        xEventGroupSetBits(g, STA_STOPPED);
    }
}

static bool online(void)
{
    esp_netif_ip_info_t info;
    return wifi_started && (xEventGroupGetBits(events) & IP_UP) &&
           esp_netif_get_ip_info(sta, &info) == ESP_OK && info.ip.addr;
}

void clock_net_off(void)
{
    if (wifi_started) {
        if (esp_wifi_stop() == ESP_OK && wifi_handler) {
            xEventGroupWaitBits(events, STA_STOPPED, pdFALSE, pdFALSE, pdMS_TO_TICKS(1000));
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
    if (sta) {
        esp_netif_destroy_default_wifi(sta);
        sta = NULL;
    }
    if (events) {
        vEventGroupDelete(events);
        events = NULL;
    }
}

static esp_err_t join(const clock_credential_t *c, uint32_t timeout_ms)
{
    clock_net_off();
    esp_netif_config_t ncfg = ESP_NETIF_DEFAULT_WIFI_STA();
    sta = esp_netif_new(&ncfg);
    events = xEventGroupCreate();
    esp_err_t err = (sta && events) ? ESP_OK : ESP_ERR_NO_MEM;
    if (err == ESP_OK) err = esp_netif_attach_wifi_station(sta);
    if (err == ESP_OK) err = esp_wifi_set_default_wifi_sta_handlers();
    wifi_init_config_t icfg = WIFI_INIT_CONFIG_DEFAULT();
    icfg.nvs_enable = 0;
    if (err == ESP_OK) {
        err = esp_wifi_init(&icfg);
        wifi_init = err == ESP_OK;
    }
    if (err == ESP_OK) err = esp_wifi_set_storage(WIFI_STORAGE_RAM);
    if (err == ESP_OK) err = esp_wifi_set_mode(WIFI_MODE_STA);
    if (err == ESP_OK) err = esp_event_handler_instance_register(WIFI_EVENT, ESP_EVENT_ANY_ID,
                                                                 on_net_event, events, &wifi_handler);
    if (err == ESP_OK) err = esp_event_handler_instance_register(IP_EVENT, IP_EVENT_STA_GOT_IP,
                                                                 on_net_event, events, &ip_handler);
    wifi_config_t cfg = {0};
    memcpy(cfg.sta.ssid, c->ssid, c->ssid_len);
    memcpy(cfg.sta.password, c->pass, c->pass_len);
    cfg.sta.threshold.authmode = c->security ? WIFI_AUTH_WPA2_PSK : WIFI_AUTH_OPEN;
    cfg.sta.sae_pwe_h2e = WPA3_SAE_PWE_BOTH;
    if (err == ESP_OK) err = esp_wifi_set_config(WIFI_IF_STA, &cfg);
    mbedtls_platform_zeroize(&cfg, sizeof(cfg));
    if (err == ESP_OK) {
        err = esp_wifi_start();
        wifi_started = err == ESP_OK;
    }
    if (err == ESP_OK) err = esp_wifi_connect();
    if (err == ESP_OK) {
        EventBits_t bits = xEventGroupWaitBits(events, IP_UP | IP_DOWN, pdFALSE, pdFALSE,
                                               pdMS_TO_TICKS(timeout_ms));
        if (!(bits & IP_UP)) err = bits & IP_DOWN ? ESP_FAIL : ESP_ERR_TIMEOUT;
    }
    if (err == ESP_OK) {
        wifi_ap_record_t ap;
        if (!online() || esp_wifi_sta_get_ap_info(&ap) != ESP_OK) err = ESP_FAIL;
        else if (c->security ? !(ap.authmode == WIFI_AUTH_WPA2_PSK || ap.authmode == WIFI_AUTH_WPA_WPA2_PSK ||
                                 ap.authmode == WIFI_AUTH_WPA3_PSK || ap.authmode == WIFI_AUTH_WPA2_WPA3_PSK)
                            : ap.authmode != WIFI_AUTH_OPEN) err = ESP_ERR_NOT_SUPPORTED;
    }
    if (err != ESP_OK) clock_net_off();
    return err;
}

esp_err_t clock_net_connect(void)
{
    clock_credential_t c = {0};
    esp_err_t err = init_core();
    if (err == ESP_OK) err = clock_store_load(&c);
    if (err == ESP_OK) err = join(&c, 20000);
    mbedtls_platform_zeroize(&c, sizeof(c));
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

/* Plaintext exists only inside the authenticated protocomm callback and worker.
 * The BLE host never blocks on a Wi-Fi association or FAT operation. */
enum { UNSEEN, PARTIAL, RECEIVED, TESTING_STA, IP_OK, SAVED, STA_FAILED, CARD_FAILED, INVALID, BUSY };
typedef struct {
    uint32_t id;
    uint8_t phase;
    uint16_t total, used;
    uint8_t bytes[3 + 32 + 64];
    bool ack;
    int64_t last_fragment;
    clock_credential_t c;
} transaction_t;
static portMUX_TYPE txn_lock = portMUX_INITIALIZER_UNLOCKED;

static uint32_t get32(const uint8_t *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static uint8_t accept_fragment(transaction_t *t, uint32_t id, uint16_t total, uint16_t offset,
                               const uint8_t *chunk, size_t count)
{
    if (!count || total < 4 || total > sizeof(t->bytes) || offset > total || count > total - offset) return INVALID;
    if (id != t->id) {
        if (t->phase > UNSEEN && t->phase < STA_FAILED) return BUSY;
        if (offset != 0) return INVALID;
        mbedtls_platform_zeroize(t, sizeof(*t));
        t->phase = PARTIAL;
        t->id = id;
        t->total = total;
    }
    if (t->phase != PARTIAL) return t->phase;
    if (offset != t->used || total != t->total) return INVALID;
    memcpy(t->bytes + offset, chunk, count);
    t->used += count;
    t->last_fragment = esp_timer_get_time();
    if (t->used == total) {
        t->c.security = t->bytes[0];
        t->c.ssid_len = t->bytes[1];
        t->c.pass_len = t->bytes[2];
        t->c.utc_offset_hours = 8;
        t->phase = INVALID;
        if (t->c.ssid_len <= sizeof(t->c.ssid) && t->c.pass_len <= sizeof(t->c.pass) &&
            total == 3 + t->c.ssid_len + t->c.pass_len) {
            memcpy(t->c.ssid, t->bytes + 3, t->c.ssid_len);
            memcpy(t->c.pass, t->bytes + 3 + t->c.ssid_len, t->c.pass_len);
            if (clock_credential_valid(&t->c)) t->phase = RECEIVED;
        }
        mbedtls_platform_zeroize(t->bytes, sizeof(t->bytes));
        if (t->phase == INVALID) mbedtls_platform_zeroize(&t->c, sizeof(t->c));
    }
    return t->phase;
}

static esp_err_t endpoint(uint32_t session, const uint8_t *in, ssize_t len,
                          uint8_t **out, ssize_t *size, void *ctx)
{
    transaction_t *t = ctx;
    uint32_t id = len >= 5 ? get32(in + 1) : 0;
    uint8_t phase = INVALID;
    if (len >= 5 && id) {
        portENTER_CRITICAL(&txn_lock);
        if (in[0] == 1 && len >= 10) {
            phase = accept_fragment(t, id, in[5] | (uint16_t)in[6] << 8, in[7] | (uint16_t)in[8] << 8,
                                    in + 9, len - 9);
        } else if (len == 5 && (in[0] == 2 || in[0] == 3)) {
            phase = t->id == id ? t->phase : UNSEEN;
            if (in[0] == 3 && phase == SAVED) t->ack = true;
        }
        portEXIT_CRITICAL(&txn_lock);
    }
    /* IDF owns this freshly allocated decrypted buffer and frees it immediately
     * after the handler returns; do not leave a password in the freed block. */
    if (len > 0) mbedtls_platform_zeroize((void *)in, len);
    *out = malloc(5);
    if (!*out) return ESP_ERR_NO_MEM;
    (*out)[0] = phase;
    for (int i = 0; i < 4; ++i) (*out)[i+1] = id >> (8*i);
    *size = 5;
    return ESP_OK;
}

static esp_err_t window(transaction_t *t)
{
    int64_t deadline = esp_timer_get_time() + MS_US(180000);
    int64_t receipt_deadline = 0;
    esp_err_t last = ESP_ERR_TIMEOUT;
    while (esp_timer_get_time() < deadline) {
        int64_t now = esp_timer_get_time();
        bool run, ack;
        clock_credential_t c;
        portENTER_CRITICAL(&txn_lock);
        if (t->phase == PARTIAL && now - t->last_fragment > MS_US(10000)) {
            mbedtls_platform_zeroize(t, sizeof(*t));
        }
        run = t->phase == RECEIVED;
        ack = t->ack;
        if (run) {
            c = t->c;
            mbedtls_platform_zeroize(&t->c, sizeof(t->c));
            t->phase = TESTING_STA;
        }
        portEXIT_CRITICAL(&txn_lock);
        if (receipt_deadline && (now > receipt_deadline || ack)) {
            if (ack) vTaskDelay(pdMS_TO_TICKS(350));
            break;
        }
        if (run) {
            int64_t remaining = (deadline - now) / 1000;
            last = join(&c, remaining > 20000 ? 20000 : (uint32_t)remaining);
            uint8_t phase = STA_FAILED;
            if (last == ESP_OK) {
                portENTER_CRITICAL(&txn_lock);
                t->phase = IP_OK;
                portEXIT_CRITICAL(&txn_lock);
                last = clock_store_save(&c);
                phase = last == ESP_OK ? SAVED : CARD_FAILED;
            }
            mbedtls_platform_zeroize(&c, sizeof(c));
            if (last == ESP_OK) receipt_deadline = esp_timer_get_time() + MS_US(8000);
            else clock_net_off();
            portENTER_CRITICAL(&txn_lock);
            t->phase = phase;
            portEXIT_CRITICAL(&txn_lock);
        }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    return last == ESP_OK && !online() ? ESP_FAIL : last;
}

esp_err_t clock_net_provision(void)
{
    clock_net_off();
    esp_err_t err = init_core();
    if (err != ESP_OK) return err;
    static protocomm_ble_name_uuid_t endpoints[] = {
        {"proto-ver", 0xf101}, {"prov-session", 0xf102}, {"flower-net", 0xf103},
    };
    /* a3c4f100-4191-45ab-91ad-3651db2fb640, Bluetooth little endian */
    protocomm_ble_config_t ble = {
        .service_uuid = {0x40,0xb6,0x2f,0xdb,0x51,0x36,0xad,0x91,0xab,0x45,0x91,0x41,0x00,0xf1,0xc4,0xa3},
        .nu_lookup = endpoints, .nu_lookup_count = 3,
    };
    uint8_t salt[16], verifier[384], key[32], zero[32] = {0};
    err = clock_factory_blob("tfkey", key, sizeof(key));
    if (err == ESP_OK && !memcmp(key, zero, sizeof(key))) err = ESP_ERR_INVALID_STATE;
    mbedtls_platform_zeroize(key, sizeof(key));
    if (err == ESP_OK) err = clock_factory_blob("salt", salt, sizeof(salt));
    if (err == ESP_OK) err = clock_factory_blob("verifier", verifier, sizeof(verifier));
    if (err == ESP_OK && (!clock_sec2_valid_verifier(verifier) ||
        !memcmp(salt, zero, sizeof(salt)))) err = ESP_ERR_INVALID_STATE;
    nvs_handle_t nvs;
    if (err == ESP_OK) err = nvs_open(CLOCK_FACTORY_NS, NVS_READONLY, &nvs);
    if (err == ESP_OK) {
        size_t size = sizeof(ble.device_name);
        err = nvs_get_str(nvs, "identity", ble.device_name, &size);
        nvs_close(nvs);
        if (err == ESP_ERR_NVS_NOT_FOUND) err = ESP_ERR_NOT_FOUND;
        if (err == ESP_OK && !clock_identity_valid(ble.device_name, size)) err = ESP_ERR_INVALID_STATE;
    }
    transaction_t t = {0};
    protocomm_t *pc = NULL;
    if (err == ESP_OK && !(pc = protocomm_new())) err = ESP_ERR_NO_MEM;
    protocomm_security2_params_t params = {.salt = (char *)salt, .salt_len = sizeof(salt),
                                          .verifier = (char *)verifier, .verifier_len = sizeof(verifier)};
    if (err == ESP_OK) err = protocomm_set_security(pc, "prov-session", &clock_sec2, &params);
    if (err == ESP_OK) err = protocomm_set_version(pc, "proto-ver", "flower/1;sec=2;patch=1");
    if (err == ESP_OK) err = protocomm_add_endpoint(pc, "flower-net", endpoint, &t);
    if (err == ESP_OK) err = protocomm_ble_start(pc, &ble);
    if (err == ESP_OK) {
        err = window(&t);
        esp_err_t stopped = protocomm_ble_stop(pc);
        if (stopped != ESP_OK) err = stopped;
    }
    if (pc) protocomm_delete(pc);
    mbedtls_platform_zeroize(&t, sizeof(t));
    mbedtls_platform_zeroize(verifier, sizeof(verifier));
    mbedtls_platform_zeroize(salt, sizeof(salt));
    if (err != ESP_OK) clock_net_off();
    return err;
}
