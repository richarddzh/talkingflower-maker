#include "clock_dialog.h"

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "clock_cloud.h"
#include "clock_cloud_keys.h"
#include "esp_random.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "key_wav.h"
#include "mbedtls/platform_util.h"

#define REPLY_NAME "/tf/TMP/R0000000.WAV"

static bool capture_name(const char *path)
{
    const char prefix[] = "/tf/TMP/IN";
    if (!path || strncmp(path, prefix, sizeof(prefix) - 1)) return false;
    const char *hex = path + sizeof(prefix) - 1;
    return strspn(hex, "0123456789ABCDEF") == 6 && !strcmp(hex + 6, ".WAV");
}

static esp_err_t captured_pcm(int fd, size_t *size)
{
    off_t length = lseek(fd, 0, SEEK_END);
    if (length <= (int)sizeof(wav_header_t) || length > (int)sizeof(wav_header_t) + 320000 ||
        (length & 1)) return ESP_ERR_INVALID_SIZE;
    *size = length - sizeof(wav_header_t);
    wav_header_t header, expected = mic_wav_header(*size / 2);
    if (lseek(fd, 0, SEEK_SET) != 0 || read(fd, &header, sizeof(header)) != sizeof(header)) return ESP_FAIL;
    // Leave the descriptor at the first sample. Never send the RIFF header to ASR.
    return memcmp(&header, &expected, sizeof(header)) ? ESP_ERR_INVALID_RESPONSE : ESP_OK;
}

esp_err_t clock_dialog(const char *input_wav, char *reply_path, size_t capacity)
{
    if (!reply_path || !capacity) return ESP_ERR_INVALID_ARG;
    reply_path[0] = 0;
    if (capacity < sizeof(REPLY_NAME) || !capture_name(input_wav)) return ESP_ERR_INVALID_ARG;
    if (time(NULL) < 1704067200) return ESP_ERR_INVALID_STATE;
    // STA association has its own 20 s cap; the three direct requests share the remaining 70 s.
    int64_t until = cloud_deadline(INT64_MAX, 70000);
    clock_cloud_keys_t *keys = calloc(1, sizeof(*keys));
    if (!keys) return ESP_ERR_NO_MEM;
    const char *stage = "TF cloud settings";
    esp_err_t err = clock_cloud_keys_load(keys);
    if (err == ESP_ERR_NOT_FOUND) err = ESP_ERR_INVALID_STATE; // NOT_FOUND means no speech to the controller.
    int in = -1, out = -1;
    char name[sizeof(REPLY_NAME)];
    char *transcript = NULL, *answer = NULL;
    size_t pcm = 0;
    if (err != ESP_OK) goto end;
    stage = "TF input WAV";
    in = open(input_wav, O_RDONLY);
    err = in < 0 ? ESP_FAIL : captured_pcm(in, &pcm);
    if (err != ESP_OK) goto end;
    // Reserve only this turn's reply before any chargeable request.
    stage = "TF reply file";
    for (unsigned i = 0; i < 16; ++i) {
        snprintf(name, sizeof(name), "/tf/TMP/R%07" PRIX32 ".WAV", esp_random() & UINT32_C(0xfffffff));
        out = open(name, O_CREAT | O_EXCL | O_RDWR, 0600);
        if (out >= 0 || errno != EEXIST) break;
    }
    wav_header_t header = mic_wav_header(0);
    if (out < 0) { err = ESP_FAIL; goto end; }

    stage = "ASR";
    err = clock_cloud_asr(keys->asr_key, in, pcm, cloud_deadline(until, 30000), &transcript);
    mbedtls_platform_zeroize(keys->asr_key, sizeof(keys->asr_key));
    if (close(in) != 0 && err == ESP_OK) err = ESP_FAIL;
    in = -1;
    if (err != ESP_OK) goto end;
    stage = "Agent";
    err = clock_cloud_agent(keys->agent_key, keys->bot_id, transcript, out, cloud_deadline(until, 27000), &answer);
    mbedtls_platform_zeroize(keys->agent_key, sizeof(keys->agent_key));
    mbedtls_platform_zeroize(keys->bot_id, sizeof(keys->bot_id));
    cloud_free_text(transcript);
    transcript = NULL;
    if (err != ESP_OK) goto end;
    stage = "TF prepare TTS WAV";
    if (lseek(out,0,SEEK_SET)!=0 || ftruncate(out,0)!=0 ||
        write(out,&header,sizeof(header))!=sizeof(header)) { err=ESP_FAIL; goto end; }
    stage = "TTS";
    err = clock_cloud_tts(keys->tts_key, answer, out, cloud_deadline(until, 35000), &pcm);
    if (err == ESP_OK) {
        stage = "TF finish TTS WAV";
        header = mic_wav_header(pcm / 2);
        if (lseek(out, 0, SEEK_CUR) != (off_t)(sizeof(header) + pcm) || lseek(out, 0, SEEK_SET) != 0 ||
            write(out, &header, sizeof(header)) != sizeof(header) || fsync(out) != 0) err = ESP_FAIL;
    }
end:
    mbedtls_platform_zeroize(keys, sizeof(*keys));
    free(keys);
    cloud_free_text(transcript);
    cloud_free_text(answer);
    if (in >= 0) close(in);
    if (out >= 0) {
        if (close(out) != 0 && err == ESP_OK) err = ESP_FAIL;
        if (err == ESP_OK && esp_timer_get_time() >= until) err = ESP_ERR_TIMEOUT;
        if (err == ESP_OK) memcpy(reply_path, name, sizeof(name));
        else unlink(name);
    }
    if (err != ESP_OK) {
        ESP_LOGW("clock_dialog","%s: %s",stage,esp_err_to_name(err));
        FILE *diag=fopen("/tf/TMP/LASTERR.TXT","w");
        if (diag) {
            bool written=fprintf(diag,"time=%lld\nstage=%s\nerror=%s\n",
                                 (long long)time(NULL),stage,esp_err_to_name(err))>0;
            if (fclose(diag) || !written) ESP_LOGW("clock_dialog","Could not write LASTERR.TXT");
        } else ESP_LOGW("clock_dialog","Could not open LASTERR.TXT");
    }
    return err;
}
