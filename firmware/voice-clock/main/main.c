#include "board.h"
#include "clock_dialog.h"
#include "clock_media.h"
#include "clock_network.h"
#include "clock_schedule.h"
#include "diagnostics.h"

#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/time.h>
#include <unistd.h>
#include "esp_attr.h"
#include "esp_crc.h"
#include "esp_log.h"
#include "esp_sleep.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG="voice_clock";
enum { RTC_VERSION=0x464c4301, PREWAKE_US=800000 };
typedef struct {
    uint32_t version;
    bool time_valid, waiting_release;
    time_t pending, last;
    voice_history_t history;
    uint32_t crc;
} runtime_t;
static RTC_DATA_ATTR runtime_t saved;
static bool mounted;
extern const uint8_t card_error_start[] asm("_binary_card_error_wav_start");
extern const uint8_t card_error_end[] asm("_binary_card_error_wav_end");

static uint32_t checksum(void)
{
    return esp_crc32_le(0,(const uint8_t *)&saved,offsetof(runtime_t,crc));
}

static int64_t wall_us(void)
{
    struct timeval t;
    gettimeofday(&t,NULL);
    return (int64_t)t.tv_sec*1000000+t.tv_usec;
}

static void log_error(const char *action, esp_err_t err)
{
    if (err!=ESP_OK) ESP_LOGW(TAG,"%s: %s",action,esp_err_to_name(err));
}

static void prompt(const char *name)
{
    char path[40];
    snprintf(path,sizeof(path),"/tf/VOICE/SYS/%s.WAV",name);
    log_error(name,clock_play_wav(path));
}

static void drop_temp(const char *path)
{
    // Both producers hand back only files created exclusively for this transaction.
    if (path[0] && (!strncmp(path,"/tf/TMP/",8)) && unlink(path)!=0)
        ESP_LOGW(TAG,"Could not remove this transaction's temporary file");
}

static bool ensure_card(void)
{
    if (mounted) return true;
    esp_err_t err=clock_card_mount();
    if (err==ESP_OK) {
        err=clock_check_voice_pack();
        if (err!=ESP_OK) log_error("Rejecting missing/wrong voice pack; unmount",clock_card_unmount());
    }
    mounted=err==ESP_OK;
    if (!mounted) {
        log_error("TF mount or voice pack",err);
        log_error("card alert",clock_play_wav_buffer(card_error_start,card_error_end-card_error_start));
    }
    return mounted;
}

static bool first_sync(void)
{
    esp_err_t err=clock_net_connect();
    if (err!=ESP_OK) {
        log_error("STA",err);
        prompt("PAIR");
        err=clock_net_provision();
        if (err!=ESP_OK) {
            log_error("provision",err);
            clock_net_off();
            prompt(err==ESP_ERR_TIMEOUT ? "CANCEL" : "NOSAVE");
            return false;
        }
    }
    err=clock_net_sync_time();
    clock_net_off();
    if (err!=ESP_OK || time(NULL)<1704067200) {
        log_error("first sync",err!=ESP_OK?err:ESP_ERR_INVALID_STATE);
        prompt("NTPTIME");
        return false;
    }
    saved.time_valid=true;
    saved.pending=clock_next_slot(time(NULL));
    prompt("SYNCOK");
    return true;
}

static bool handle_key(void)
{
    bool long_press=false;
    time_t released_at=0;
    char input[64]="",reply[64]="";
    esp_err_t err=clock_record_key(input,sizeof(input),&long_press,&released_at);
    if (!ensure_card()) return false;
    if (err!=ESP_OK) {
        log_error("record key",err);
        if (err==ESP_ERR_NOT_FOUND && long_press) prompt("NOVOICE");
        else prompt("RECFAIL");
        return false;
    }
    // At the duration cap the capture driver may return before physical release.
    // Never submit while held. A stuck key cancels rather than keeping the MCU awake.
    if (long_press && !gpio_get_level(PIN_KEY)) {
        int high=0;
        for (int i=0;i<200 && high<3;++i) {
            vTaskDelay(pdMS_TO_TICKS(10));
            high=gpio_get_level(PIN_KEY) ? high+1 : 0;
        }
        if (high<3) {drop_temp(input);ESP_LOGW(TAG,"Held beyond recording window; turn cancelled");return false;}
    }
    if (!saved.time_valid) {
        prompt("NOTIME");
        if (!first_sync()) {drop_temp(input);return false;}
        released_at=time(NULL); // No valid pre-sync release timestamp existed.
    }
    if (!long_press) {
        bool due=clock_slot_due(released_at,saved.pending,saved.last);
        if (due) saved.last=saved.pending;
        err=clock_announce(released_at,true,due,&saved.history);
        if (err!=ESP_ERR_NOT_FINISHED) log_error("manual time",err);
        return err==ESP_ERR_NOT_FINISHED;
    }
    err=clock_net_connect(); // Explicit conversation only. No BLE or SNTP retry here.
    if (err!=ESP_OK) {
        log_error("conversation STA",err); clock_net_off(); drop_temp(input); prompt("OFFLINE"); return false;
    }
    err=clock_dialog(input,reply,sizeof(reply));
    clock_net_off();
    drop_temp(input);
    bool interrupted=false;
    if (err==ESP_OK) {
        err=clock_play_wav(reply);
        interrupted=err==ESP_ERR_NOT_FINISHED;
        if (!interrupted) log_error("reply playback",err);
    }
    else {log_error("conversation",err);prompt(err==ESP_ERR_NOT_FOUND?"NOVOICE":"SVCFAIL");}
    drop_temp(reply);
    return interrupted;
}

static void pins_ready(void)
{
    ESP_ERROR_CHECK(gpio_set_level(PIN_TF_CS,1));
    ESP_ERROR_CHECK(gpio_set_direction(PIN_TF_CS,GPIO_MODE_OUTPUT));
    clock_audio_idle();
    ESP_ERROR_CHECK(gpio_set_direction(PIN_KEY,GPIO_MODE_INPUT));
    ESP_ERROR_CHECK(gpio_set_pull_mode(PIN_KEY,GPIO_PULLUP_ONLY));
    gpio_deep_sleep_hold_dis();
    ESP_ERROR_CHECK(gpio_hold_dis(PIN_TF_CS));
    ESP_ERROR_CHECK(gpio_hold_dis(PIN_AMP_SD));
}

static void sleep_until_event(void)
{
    clock_net_off();
    if (mounted) log_error("TF unmount",clock_card_unmount());
    mounted=false;
    clock_audio_idle();
    ESP_ERROR_CHECK(gpio_set_level(PIN_TF_CS,1));
    ESP_ERROR_CHECK(gpio_set_direction(PIN_TF_CS,GPIO_MODE_OUTPUT));
    ESP_ERROR_CHECK(gpio_hold_en(PIN_TF_CS));
    ESP_ERROR_CHECK(gpio_hold_en(PIN_AMP_SD));
    gpio_deep_sleep_hold_en();
    if (saved.time_valid) {
        // A short event can come due during unmount; preserve the pending slot.
        int64_t delay=(int64_t)saved.pending*1000000-wall_us()-PREWAKE_US;
        ESP_ERROR_CHECK(esp_sleep_enable_timer_wakeup(delay>1000?(uint64_t)delay:1000));
    }
    bool down=!gpio_get_level(PIN_KEY);
    // Only a previously consumed held key waits for release. A new press between
    // media shutdown and sleep must still wake immediately at low level.
    saved.waiting_release=down && saved.waiting_release;
    ESP_ERROR_CHECK(esp_deep_sleep_enable_gpio_wakeup(1ULL<<PIN_KEY,saved.waiting_release?
        ESP_GPIO_WAKEUP_GPIO_HIGH:ESP_GPIO_WAKEUP_GPIO_LOW));
    saved.version=RTC_VERSION;
    saved.crc=checksum();
    esp_deep_sleep_start();
}

void app_main(void)
{
    esp_sleep_wakeup_cause_t cause=esp_sleep_get_wakeup_cause();
    bool resumed=esp_reset_reason()==ESP_RST_DEEPSLEEP && saved.version==RTC_VERSION && saved.crc==checksum();
    if (!resumed) memset(&saved,0,sizeof(saved));
    setenv("TZ","CST-8",1); tzset();
    pins_ready();
    bool key_wake=cause==ESP_SLEEP_WAKEUP_GPIO && !saved.waiting_release;
    bool release_only=cause==ESP_SLEEP_WAKEUP_GPIO && saved.waiting_release;
    if (release_only && gpio_get_level(PIN_KEY)) saved.waiting_release=false;
    if (release_only && (!saved.time_valid || wall_us()+PREWAKE_US<(int64_t)saved.pending*1000000)) {
        sleep_until_event(); return;
    }
    if (!resumed && !board_led_off()) ESP_LOGW(TAG,"Board LED shutdown failed");
    bool key=key_wake || (!saved.waiting_release && !gpio_get_level(PIN_KEY));
    // On a GPIO wake do not lose the start of the hold to a slow FAT mount.
    if ((!resumed || !key) && !ensure_card()) {
        if (saved.time_valid) saved.pending=clock_next_slot(time(NULL));
        saved.waiting_release=!gpio_get_level(PIN_KEY);
        sleep_until_event(); return;
    }
    if (!resumed) first_sync();
    esp_err_t err;
    for (;;) {
        if (key) {
            key=handle_key();
            saved.waiting_release=!key && !gpio_get_level(PIN_KEY);
            if (key) continue;
        }
        time_t now=time(NULL);
        if (!saved.time_valid) break;
        if (clock_slot_due(now,saved.pending,saved.last)) {
            saved.last=saved.pending;
            err=clock_announce(saved.pending,false,false,&saved.history);
            if (err==ESP_ERR_NOT_FINISHED && !saved.waiting_release) key=true;
            else log_error("scheduled voice",err);
            if (key) continue;
        }
        if (saved.pending<=now || saved.pending<=saved.last) saved.pending=clock_next_slot(now);
        if (!saved.waiting_release && !gpio_get_level(PIN_KEY)) { key=true; continue; }
        if (saved.pending<=0) {saved.time_valid=false;ESP_LOGE(TAG,"No valid next RTC slot");break;}
        int64_t wait=(int64_t)saved.pending*1000000-wall_us();
        if (wait>PREWAKE_US+250000) break;
        // The pre-wake window is spent awake without radios. Do not speak early.
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    sleep_until_event();
}
