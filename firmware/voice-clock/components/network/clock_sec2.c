#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

#include "clock_sec2.h"
#include "esp_random.h"
#include "esp_srp.h"
#include "mbedtls/dhm.h"
#include "mbedtls/gcm.h"
#include "mbedtls/platform_util.h"
#include "session.pb-c.h"

typedef enum { CLOSED, HELLO, PROOF, READY } phase_t;
typedef struct {
    phase_t phase;
    uint32_t id, counter;
    char user[30];
    size_t user_len;
    esp_srp_handle_t *srp;
    char *shared; /* owned by srp */
    mbedtls_gcm_context gcm;
    uint8_t iv[12];
} session_t;

static const uint8_t prime[] = MBEDTLS_DHM_RFC3526_MODP_3072_P_BIN;

bool clock_sec2_valid_verifier(const uint8_t v[384])
{
    uint8_t nonzero = 0;
    for (size_t i = 0; i < 383; ++i) nonzero |= v[i];
    return (nonzero || v[383] > 1) && memcmp(v, prime, 384) < 0;
}

static void reset(session_t *s)
{
    if (s->shared) mbedtls_platform_zeroize(s->shared, 64);
    esp_srp_free(s->srp);
    mbedtls_gcm_free(&s->gcm);
    mbedtls_platform_zeroize(s, sizeof(*s));
    mbedtls_gcm_init(&s->gcm);
}

static esp_err_t init(void **ctx)
{
    session_t *s = calloc(1, sizeof(*s));
    if (!s) return ESP_ERR_NO_MEM;
    mbedtls_gcm_init(&s->gcm);
    *ctx = s;
    return ESP_OK;
}

static esp_err_t cleanup(void *ctx)
{
    if (ctx) {
        reset(ctx);
        free(ctx);
    }
    return ESP_OK;
}

static esp_err_t open_session(void *ctx, uint32_t id)
{
    session_t *s = ctx;
    reset(s);
    s->phase = HELLO;
    s->id = id;
    return ESP_OK;
}

static esp_err_t close_session(void *ctx, uint32_t id)
{
    session_t *s = ctx;
    if (id == s->id) reset(s);
    return ESP_OK;
}

static esp_err_t reply(Sec2Payload *payload, uint8_t **out, ssize_t *size)
{
    SessionData msg = SESSION_DATA__INIT;
    msg.proto_case = SESSION_DATA__PROTO_SEC2;
    msg.sec_ver = SEC_SCHEME_VERSION__SecScheme2;
    msg.sec2 = payload;
    *size = session_data__get_packed_size(&msg);
    *out = malloc(*size);
    if (!*out) return ESP_ERR_NO_MEM;
    session_data__pack(&msg, *out);
    return ESP_OK;
}

static esp_err_t hello(session_t *s, const protocomm_security2_params_t *params,
                       const S2SessionCmd0 *cmd, uint8_t **out, ssize_t *size)
{
    ProtobufCBinaryData a = cmd->client_pubkey, u = cmd->client_username;
    /* Canonical, full-width nonzero A, strictly smaller than N.
     * The SDK public SRP helper does not perform this public-value check. */
    if (a.len != sizeof(prime) || a.data[0] == 0 || memcmp(a.data, prime, a.len) >= 0 ||
        !u.len || u.len > sizeof(s->user)) return ESP_ERR_INVALID_ARG;
    memcpy(s->user, u.data, u.len);
    s->user_len = u.len;
    s->srp = esp_srp_init(ESP_NG_3072);
    if (!s->srp) return ESP_ERR_NO_MEM;
    char *b = NULL;
    int blen = 0;
    uint16_t klen = 0;
    esp_err_t err = esp_srp_set_salt_verifier(s->srp, params->salt, params->salt_len,
                                               params->verifier, params->verifier_len);
    if (err == ESP_OK) err = esp_srp_srv_pubkey_from_salt_verifier(s->srp, &b, &blen);
    if (err == ESP_OK && (!b || blen <= 0 || blen > sizeof(prime))) err = ESP_FAIL;
    if (err == ESP_OK) err = esp_srp_get_session_key(s->srp, (char *)a.data, a.len, &s->shared, &klen);
    if (err != ESP_OK || klen != 64) return ESP_FAIL;
    S2SessionResp0 r = S2_SESSION_RESP0__INIT;
    r.device_pubkey = (ProtobufCBinaryData){blen, (uint8_t *)b};
    r.device_salt = (ProtobufCBinaryData){params->salt_len, (uint8_t *)params->salt};
    Sec2Payload payload = SEC2_PAYLOAD__INIT;
    payload.msg = SEC2_MSG_TYPE__S2Session_Response0;
    payload.payload_case = SEC2_PAYLOAD__PAYLOAD_SR0;
    payload.sr0 = &r;
    s->phase = PROOF;
    return reply(&payload, out, size);
}

static esp_err_t prove(session_t *s, const S2SessionCmd1 *cmd, uint8_t **out, ssize_t *size)
{
    if (cmd->client_proof.len != 64) return ESP_ERR_INVALID_ARG;
    uint8_t proof[64];
    esp_err_t err = esp_srp_exchange_proofs(s->srp, s->user, s->user_len,
                                            (char *)cmd->client_proof.data, (char *)proof);
    if (err != ESP_OK) return err;
    if (mbedtls_gcm_setkey(&s->gcm, MBEDTLS_CIPHER_ID_AES, (uint8_t *)s->shared, 256)) return ESP_FAIL;
    mbedtls_platform_zeroize(s->shared, 64);
    s->shared = NULL;
    esp_srp_free(s->srp);
    s->srp = NULL;
    esp_fill_random(s->iv, 8); /* BLE is on */
    s->counter = 1;
    s->iv[11] = 1;
    S2SessionResp1 r = S2_SESSION_RESP1__INIT;
    r.device_nonce = (ProtobufCBinaryData){sizeof(s->iv), s->iv};
    r.device_proof = (ProtobufCBinaryData){sizeof(proof), proof};
    Sec2Payload payload = SEC2_PAYLOAD__INIT;
    payload.msg = SEC2_MSG_TYPE__S2Session_Response1;
    payload.payload_case = SEC2_PAYLOAD__PAYLOAD_SR1;
    payload.sr1 = &r;
    s->phase = READY;
    err = reply(&payload, out, size);
    mbedtls_platform_zeroize(proof, sizeof(proof));
    return err;
}

static esp_err_t handshake(void *ctx, const void *params, uint32_t id, const uint8_t *in,
                           ssize_t len, uint8_t **out, ssize_t *size, void *unused)
{
    session_t *s = ctx;
    if (!params || s->phase == CLOSED || s->id != id || len <= 0 || len > 512) return ESP_ERR_INVALID_ARG;
    SessionData *msg = session_data__unpack(NULL, len, in);
    esp_err_t err = ESP_ERR_INVALID_ARG;
    if (msg && msg->sec_ver == SEC_SCHEME_VERSION__SecScheme2 &&
        msg->proto_case == SESSION_DATA__PROTO_SEC2 && msg->sec2) {
        Sec2Payload *p = msg->sec2;
        if (s->phase == HELLO && p->msg == SEC2_MSG_TYPE__S2Session_Command0 &&
            p->payload_case == SEC2_PAYLOAD__PAYLOAD_SC0 && p->sc0) err = hello(s, params, p->sc0, out, size);
        if (s->phase == PROOF && p->msg == SEC2_MSG_TYPE__S2Session_Command1 &&
            p->payload_case == SEC2_PAYLOAD__PAYLOAD_SC1 && p->sc1) err = prove(s, p->sc1, out, size);
    }
    if (msg) session_data__free_unpacked(msg, NULL);
    if (err != ESP_OK) reset(s); /* reconnect to start a fresh handshake */
    return err;
}

static esp_err_t record(session_t *s, uint32_t id, bool encrypt, const uint8_t *in,
                        ssize_t len, uint8_t **out, ssize_t *size)
{
    if (s->phase != READY || s->id != id || s->counter == UINT32_MAX ||
        len < (encrypt ? 1 : 17) || len > (encrypt ? 496 : 512)) return ESP_ERR_INVALID_STATE;
    *size = len + (encrypt ? 16 : -16);
    *out = malloc(*size);
    if (!*out) return ESP_ERR_NO_MEM;
    uint32_t ctr = s->counter++;
    s->iv[8] = ctr >> 24;
    s->iv[9] = ctr >> 16;
    s->iv[10] = ctr >> 8;
    s->iv[11] = ctr;
    int rc = encrypt ? mbedtls_gcm_crypt_and_tag(&s->gcm, MBEDTLS_GCM_ENCRYPT, len, s->iv, 12,
                                                  NULL, 0, in, *out, 16, *out + len)
                     : mbedtls_gcm_auth_decrypt(&s->gcm, *size, s->iv, 12, NULL, 0,
                                                in + *size, 16, in, *out);
    if (rc) {
        reset(s);
        mbedtls_platform_zeroize(*out, *size);
        free(*out);
        *out = NULL;
        return ESP_FAIL;
    }
    return ESP_OK;
}

static esp_err_t encrypt(void *s, uint32_t id, const uint8_t *in, ssize_t n, uint8_t **out, ssize_t *m)
{
    return record(s, id, true, in, n, out, m);
}

static esp_err_t decrypt(void *s, uint32_t id, const uint8_t *in, ssize_t n, uint8_t **out, ssize_t *m)
{
    return record(s, id, false, in, n, out, m);
}

const protocomm_security_t clock_sec2 = {
    .ver = 2, .init = init, .cleanup = cleanup, .new_transport_session = open_session,
    .close_transport_session = close_session, .security_req_handler = handshake,
    .encrypt = encrypt, .decrypt = decrypt,
};
