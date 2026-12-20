#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "clock_net_store.h"
#include "esp_random.h"
#include "mbedtls/gcm.h"
#include "mbedtls/platform_util.h"
#include "nvs.h"

static const char *const slots[] = {"/tf/CFG/NETA.BIN", "/tf/CFG/NETB.BIN"};
static const char pending[] = "/tf/CFG/NET.NEW";
typedef struct {
    uint8_t magic[4], generation[4], nonce[12];
    uint8_t ciphertext[sizeof(clock_settings_t)], tag[16];
} envelope_t;
_Static_assert(sizeof(clock_credential_t) == 100 && offsetof(clock_settings_t, reserved) == 503 &&
               sizeof(envelope_t) == 540, "slot layout");

static bool clock_credential_valid(const clock_credential_t *c)
{
    if (!c->ssid_len || c->ssid_len > sizeof(c->ssid) || memchr(c->ssid, 0, c->ssid_len) ||
        c->utc_offset_hours != 8) return false;
    if (c->security == 0) return c->pass_len == 0;
    if (c->security != 1 || c->pass_len < 8 || c->pass_len > 64) return false;
    for (unsigned i = 0; i < c->pass_len; ++i) {
        uint8_t x = c->pass[i];
        if (x < 32 || x > 126) return false;
        if (c->pass_len == 64 && !(x >= '0' && x <= '9') &&
            !(x >= 'a' && x <= 'f') && !(x >= 'A' && x <= 'F')) return false;
    }
    return true;
}

static bool settings_valid(const clock_settings_t *s)
{
    if (!s->count || s->count > CLOCK_NET_MAX || s->wake >= 24 || s->sleep >= 24 ||
        s->wake == s->sleep || s->reserved != 0) return false;
    for (unsigned i = 0; i < s->count; ++i) {
        if (!clock_credential_valid(&s->networks[i])) return false;
    }
    return true;
}

static esp_err_t open_cipher(mbedtls_gcm_context *g, bool saving)
{
    nvs_handle_t nvs;
    uint8_t key[32] = {0};
    size_t size = sizeof(key);
    esp_err_t err = nvs_open("flower", saving ? NVS_READWRITE : NVS_READONLY, &nvs);
    if (err == ESP_OK) {
        err = nvs_get_blob(nvs, "tfkey", key, &size);
        if (saving && err == ESP_ERR_NVS_NOT_FOUND) {
            // The setup AP is running, providing RF entropy.
            esp_fill_random(key, sizeof(key));
            size = sizeof(key);
            err = nvs_set_blob(nvs, "tfkey", key, size);
            if (err == ESP_OK) err = nvs_commit(nvs);
        }
        nvs_close(nvs);
    }
    if (err == ESP_ERR_NVS_NOT_FOUND) err = ESP_ERR_NOT_FOUND;
    if (err == ESP_OK && (size != sizeof(key) || !memcmp(key, (uint8_t[32]){0}, sizeof(key)) ||
        mbedtls_gcm_setkey(g, MBEDTLS_CIPHER_ID_AES, key, 256))) err = ESP_FAIL;
    mbedtls_platform_zeroize(key, sizeof(key));
    return err;
}

static esp_err_t read_slot(mbedtls_gcm_context *g, const char *path, clock_settings_t *out, uint32_t *gen)
{
    FILE *f = fopen(path, "rb");
    if (!f) return errno == ENOENT ? ESP_ERR_NOT_FOUND : ESP_FAIL;
    envelope_t e;
    size_t n = fread(&e, 1, sizeof(e), f);
    int extra = fgetc(f);
    bool io_error = ferror(f);
    if (fclose(f) != 0 || io_error) return ESP_FAIL;
    bool legacy = n == 136 && !memcmp(e.magic, "TFN1", 4);
    bool v2 = n == 539 && !memcmp(e.magic, "TFN2", 4);
    if (extra != EOF || (!legacy && !v2 && (n != sizeof(e) || memcmp(e.magic, "TFN3", 4))))
        return ESP_ERR_INVALID_CRC;
    *out = (clock_settings_t){ .wake = CLOCK_WAKE_DEFAULT, .sleep = CLOCK_SLEEP_DEFAULT, .count = 1 };
    uint8_t *dest = legacy ? (uint8_t *)out->networks : (uint8_t *)out;
    if (mbedtls_gcm_auth_decrypt(g, n - offsetof(envelope_t, ciphertext) - sizeof(e.tag),
                                 e.nonce, sizeof(e.nonce), (uint8_t *)&e, 8,
                                 (uint8_t *)&e + n - sizeof(e.tag), sizeof(e.tag),
                                 e.ciphertext, dest)) return ESP_ERR_INVALID_CRC;
    out->reserved = 0;
    *gen = (uint32_t)e.generation[0] << 24 | (uint32_t)e.generation[1] << 16 |
           (uint32_t)e.generation[2] << 8 | e.generation[3];
    return *gen && settings_valid(out) ? ESP_OK : ESP_ERR_INVALID_CRC;
}

static esp_err_t newest(mbedtls_gcm_context *g, clock_settings_t *out, uint32_t *gen, int *active,
                        bool writing)
{
    *gen = 0;
    *active = -1;
    clock_settings_t tmp;
    esp_err_t result = ESP_ERR_NOT_FOUND;
    for (int i = 0; i < 2; ++i) {
        uint32_t candidate = 0;
        esp_err_t err = read_slot(g, slots[i], &tmp, &candidate);
        if (err == ESP_OK && candidate > *gen) {
            *out = tmp;
            *gen = candidate;
            *active = i;
            result = ESP_OK;
        } else if (err != ESP_OK && err != ESP_ERR_NOT_FOUND && err != ESP_ERR_INVALID_CRC) {
            /* Do not overwrite an unreadable slot: it might be the latest backup. */
            if (writing) { result = err; break; }
            if (*active == -1) result = err;
        }
    }
    mbedtls_platform_zeroize(&tmp, sizeof(tmp));
    return result;
}

esp_err_t clock_store_load(clock_settings_t *out)
{
    mbedtls_gcm_context g;
    mbedtls_gcm_init(&g);
    esp_err_t err = open_cipher(&g, false);
    uint32_t gen;
    int active;
    if (err == ESP_OK) err = newest(&g, out, &gen, &active, false);
    mbedtls_gcm_free(&g);
    return err;
}

static esp_err_t verify(mbedtls_gcm_context *g, const char *path, const clock_settings_t *c, uint32_t gen)
{
    clock_settings_t tmp;
    uint32_t actual = 0;
    esp_err_t err = read_slot(g, path, &tmp, &actual);
    if (err == ESP_OK && (actual != gen || memcmp(c, &tmp, sizeof(tmp)))) err = ESP_FAIL;
    mbedtls_platform_zeroize(&tmp, sizeof(tmp));
    return err;
}

esp_err_t clock_store_save(const clock_settings_t *c)
{
    if (!settings_valid(c)) return ESP_ERR_INVALID_ARG;
    if (mkdir("/tf/CFG", 0700) && errno != EEXIST) return ESP_FAIL;
    mbedtls_gcm_context g;
    mbedtls_gcm_init(&g);
    esp_err_t err = open_cipher(&g, true);
    clock_settings_t tmp;
    uint32_t gen = 0;
    int active = -1;
    if (err != ESP_OK) goto done;
    err = newest(&g, &tmp, &gen, &active, true);
    if (err != ESP_OK && err != ESP_ERR_NOT_FOUND) goto done;
    err = ESP_FAIL;
    if (gen == UINT32_MAX) goto done;
    ++gen;
    envelope_t e = { .magic = {'T','F','N','3'},
                     .generation = {gen >> 24, gen >> 16, gen >> 8, gen} };
    esp_fill_random(e.nonce, sizeof(e.nonce));
    if (mbedtls_gcm_crypt_and_tag(&g, MBEDTLS_GCM_ENCRYPT, sizeof(*c), e.nonce, sizeof(e.nonce),
                                  (uint8_t *)&e, 8, (const uint8_t *)c, e.ciphertext, 16, e.tag)) goto done;
    FILE *f = fopen(pending, "wb");
    if (!f) goto done;
    bool ok = fwrite(&e, 1, sizeof(e), f) == sizeof(e) && !fflush(f) && !fsync(fileno(f));
    if (fclose(f) || !ok || verify(&g, pending, c, gen) != ESP_OK) goto done;
    const char *target = slots[active == 0 ? 1 : 0];
    if (unlink(target) && errno != ENOENT) goto done;
    if (!rename(pending, target)) err = verify(&g, target, c, gen);
done:
    mbedtls_platform_zeroize(&tmp, sizeof(tmp));
    mbedtls_gcm_free(&g);
    return err;
}
