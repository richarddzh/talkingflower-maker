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
#include "clock_media.h"
#include "esp_random.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "key_wav.h"
#include "mbedtls/platform_util.h"
#include "miniz.h"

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
    if (length <= (int)sizeof(wav_header_t) || length > (int)sizeof(wav_header_t) + CLOCK_RECORD_SECONDS * MIC_RATE * 2 ||
        (length & 1)) return ESP_ERR_INVALID_SIZE;
    *size = length - sizeof(wav_header_t);
    wav_header_t header, expected = mic_wav_header(*size / 2);
    if (lseek(fd, 0, SEEK_SET) != 0 || read(fd, &header, sizeof(header)) != sizeof(header)) return ESP_FAIL;
    // Leave the descriptor at the first sample. Never send the RIFF header to ASR.
    return memcmp(&header, &expected, sizeof(header)) ? ESP_ERR_INVALID_RESPONSE : ESP_OK;
}

static int reserve_file(char name[sizeof(REPLY_NAME)], bool text)
{
    for (unsigned i = 0; i < 16; ++i) {
        snprintf(name, sizeof(REPLY_NAME), "/tf/TMP/%c%07" PRIX32 ".%s",
                 text ? 'T' : 'R', esp_random() & UINT32_C(0xfffffff), text ? "TXT" : "WAV");
        int fd = open(name, O_CREAT | O_EXCL | O_RDWR, 0600);
        if (fd >= 0 || errno != EEXIST) return fd;
    }
    return -1;
}

// Reuse the bounded allocation, not its contents. Only a verified TF read can
// supply the next request, even when a card write appears to have succeeded.
static esp_err_t stage_text(char *text)
{
    if (!text || !*text) return ESP_ERR_NOT_FOUND;
    size_t n = strlen(text);
    uint32_t crc = mz_crc32(0, (const uint8_t *)text, n);
    char name[sizeof(REPLY_NAME)];
    int fd = reserve_file(name, true);
    if (fd < 0) return ESP_FAIL;
    bool ok = write(fd, text, n) == (ssize_t)n && fsync(fd) == 0;
    mbedtls_platform_zeroize(text, n);
    if (close(fd) != 0) ok = false;
    if (ok) {
        char extra;
        fd = open(name, O_RDONLY);
        ok = fd >= 0 && read(fd, text, n) == (ssize_t)n &&
             read(fd, &extra, 1) == 0 && mz_crc32(0, (const uint8_t *)text, n) == crc;
        if (fd >= 0 && close(fd) != 0) ok = false;
    }
    if (unlink(name) != 0) ok = false;
    if (!ok) mbedtls_platform_zeroize(text, n + 1);
    return ok ? ESP_OK : ESP_FAIL;
}

static clock_command_t recognize(const char *text, const char **query)
{
    static const char *const music[] = {"播放音乐","音乐","唱首歌","放音乐","听歌","我要听歌","我要听音乐","听音乐"};
    static const struct { clock_command_t command; const char *words[20]; } groups[] = {
        {CLOCK_MUTE, {"安静","静音","不要说了","不要出声音","别说话","进入安静模式","进入静音模式","安静模式","静音模式"}},
        {CLOCK_RESYNC, {"校对时间","对准时间","时间不对啦","修正时间","时间","时钟","对准时钟","修正时钟",
                        "重新对时","校准时钟","校对时钟","对时","同步时间","同步时钟","时间同步","时钟同步",
                        "时间校对","时钟校准","重新同步时间"}},
    };
    char phrase[32];
    size_t n = 0;
    while (*text) {
        if ((unsigned char)*text <= 32 || strchr(".,!?;:'\"()", *text)) { ++text; continue; }
        if ((unsigned char)*text >= 0xe0 && (unsigned char)*text < 0xf0 &&
            strstr("，。！？；：、…“”‘’（）　", (char[]){text[0],text[1],text[2],0})) {
            text += 3;
            continue;
        }
        if (n == sizeof(phrase)-1) return CLOCK_ASK;
        phrase[n++] = *text++;
        if (((unsigned char)*text & 0xc0) == 0x80) continue;
        phrase[n] = 0;
        for (size_t i = 0; i < sizeof(music)/sizeof(*music); ++i) {
            if (!strcmp(phrase, music[i])) {
                *query = text;
                return CLOCK_MUSIC;
            }
        }
    }
    if (!n) return CLOCK_EMPTY;
    phrase[n] = 0;
    for (size_t i = 0; i < sizeof(groups)/sizeof(*groups); ++i)
        for (unsigned j = 0; groups[i].words[j]; ++j)
            if (!strcmp(phrase, groups[i].words[j])) return groups[i].command;
    return CLOCK_ASK;
}

esp_err_t clock_dialog(const char *input_wav, char *reply_path, size_t capacity, unsigned *stage,
                       clock_command_t *command, char **query)
{
    if (!command || !query) return ESP_ERR_INVALID_ARG;
    *query = NULL;
    *command = CLOCK_ASK;
    if (stage) *stage = 1;
    if (!reply_path || !capacity) return ESP_ERR_INVALID_ARG;
    reply_path[0] = 0;
    if (!stage || capacity < sizeof(REPLY_NAME) || !capture_name(input_wav)) return ESP_ERR_INVALID_ARG;
    if (time(NULL) < 1704067200) return ESP_ERR_INVALID_STATE;
    // STA association is bounded separately for each saved network.
    int64_t until = cloud_deadline(INT64_MAX, 150000);
    clock_cloud_keys_t *keys = calloc(1, sizeof(*keys));
    if (!keys) return ESP_ERR_NO_MEM;
    const char *detail = "TF cloud settings";
    esp_err_t err = clock_cloud_keys_load(keys);
    if (err == ESP_ERR_NOT_FOUND) err = ESP_ERR_INVALID_STATE; // NOT_FOUND means no speech to the controller.
    int in = -1, out = -1;
    char name[sizeof(REPLY_NAME)];
    char *transcript = NULL, *answer = NULL;
    size_t pcm = 0;
    if (err != ESP_OK) goto end;
    detail = "TF input WAV";
    in = open(input_wav, O_RDONLY);
    err = in < 0 ? ESP_FAIL : captured_pcm(in, &pcm);
    if (err != ESP_OK) goto end;
    detail = "ASR";
    int64_t start = esp_timer_get_time();
    err = clock_cloud_asr(keys->asr_key, in, pcm, cloud_deadline(until, 45000), &transcript, &detail);
    ESP_LOGI("clock_dialog","input=%u ms ASR=%lld ms",(unsigned)(pcm/32),(esp_timer_get_time()-start)/1000);
    mbedtls_platform_zeroize(keys->asr_key, sizeof(keys->asr_key));
    if (close(in) != 0) { detail = "TF input close"; err = ESP_FAIL; }
    in = -1;
    if (err == ESP_ERR_NOT_FOUND) *command = CLOCK_EMPTY;
    if (err != ESP_OK) goto end;
    detail = "TF transcript";
    err = stage_text(transcript);
    if (err != ESP_OK) goto end;
    const char *suffix = NULL;
    *command = recognize(transcript, &suffix);
    if (suffix && *suffix) {
        detail = "music query";
        *query = strdup(suffix);
        if (!*query) err = ESP_ERR_NO_MEM;
    }
    if (*command == CLOCK_EMPTY) err = ESP_ERR_NOT_FOUND;
    if (*command != CLOCK_ASK) goto end;
    detail = "TF reply file";
    out = reserve_file(name, false);
    wav_header_t header = mic_wav_header(0);
    if (out < 0) { err = ESP_FAIL; goto end; }
    *stage = 2;
    detail = "Agent";
    start = esp_timer_get_time();
    err = clock_cloud_agent(keys->agent_key, keys->bot_id, transcript, out, cloud_deadline(until, 30000), &answer);
    ESP_LOGI("clock_dialog","Agent=%lld ms",(esp_timer_get_time()-start)/1000);
    mbedtls_platform_zeroize(keys->agent_key, sizeof(keys->agent_key));
    mbedtls_platform_zeroize(keys->bot_id, sizeof(keys->bot_id));
    transcript = NULL;
    if (err != ESP_OK) goto end;
    detail = "TF answer";
    err = stage_text(answer);
    if (err != ESP_OK) goto end;
    *stage = 3;
    detail = "TF prepare TTS WAV";
    if (lseek(out,0,SEEK_SET)!=0 || ftruncate(out,0)!=0 ||
        write(out,&header,sizeof(header))!=sizeof(header)) { err=ESP_FAIL; goto end; }
    detail = "TTS";
    start = esp_timer_get_time();
    pcm = 0;
    err = clock_cloud_tts(keys->tts_key, answer, out, cloud_deadline(until, 90000), &pcm);
    ESP_LOGI("clock_dialog","TTS=%lld ms output=%u ms",(esp_timer_get_time()-start)/1000,(unsigned)(pcm/32));
    answer = NULL;
    if (err == ESP_OK) {
        detail = "TF finish TTS WAV";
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
    if (err != ESP_OK && *command != CLOCK_EMPTY) {
        ESP_LOGW("clock_dialog","%s: %s",detail,esp_err_to_name(err));
        FILE *diag=fopen("/tf/TMP/LASTERR.TXT","w");
        if (diag) {
            bool written=fprintf(diag,"time=%lld\nstage=%s\nerror=%s\n",
                                 (long long)time(NULL),detail,esp_err_to_name(err))>0;
            if (fclose(diag) || !written) ESP_LOGW("clock_dialog","Could not write LASTERR.TXT");
        } else ESP_LOGW("clock_dialog","Could not open LASTERR.TXT");
    } else if (err == ESP_OK) *stage = 0;
    return err;
}
