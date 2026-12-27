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
#include "driver/usb_serial_jtag.h"
#include "esp_attr.h"
#include "esp_crc.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_sleep.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG="voice_clock";
enum { RTC_VERSION=0x464c4307, PREWAKE_US=800000 };
typedef struct {
    uint32_t version;
    bool time_valid, waiting_release, offline, mic_present, mic_checked, attempted_sync;
    bool chat_next, muted;
    unsigned wake_hour, sleep_hour;
    time_t pending, last;
    voice_history_t history;
    char last_song[CLOCK_SONG_NAME];
    uint32_t crc;
} runtime_t;
static RTC_DATA_ATTR runtime_t saved;
static bool mounted;
static int64_t usb_until;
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

static esp_err_t say(const char *name)
{
    char path[40];
    snprintf(path,sizeof(path),"/tf/VOICE/SYS/%s.WAV",name);
    return clock_play_wav(path);
}

static void prompt(const char *name) { log_error(name,say(name)); }
static esp_err_t announce_hotspot(void) { return say("APHELP"); }

static void dialog_prompt(unsigned stage)
{
    static const char *const group[]={"QUIET","ASR","AGENT","TTS"};
    static const unsigned count[]={5,3,4,2};
    char name[12];
    snprintf(name,sizeof(name),"%s%u",group[stage],1+(unsigned)esp_random()%count[stage]);
    prompt(name);
}

static time_t next_slot(time_t now)
{
    return clock_next_slot(now,saved.wake_hour,saved.sleep_hour);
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
        err=clock_check_voice_pack(&saved.history);
        if (err!=ESP_OK) log_error("Rejecting missing/wrong voice pack; unmount",clock_card_unmount());
    }
    mounted=err==ESP_OK;
    if (!mounted) {
        log_error("TF mount or voice pack",err);
        log_error("card alert",clock_play_wav_buffer(card_error_start,card_error_end-card_error_start));
    }
    return mounted;
}

static bool try_sync(void)
{
    enum { ATTEMPTS=3 };
    esp_err_t err=ESP_FAIL;
    bool connected=false;
    for (unsigned attempt=1;attempt<=ATTEMPTS;++attempt) {
        err=clock_net_connect();
        connected=err==ESP_OK;
        if (connected) err=clock_net_sync_time();
        if (err==ESP_OK) break;
        ESP_LOGW(TAG,"Startup %s %u/%u: %s",connected ? "SNTP" : "Wi-Fi",
                 attempt,ATTEMPTS,esp_err_to_name(err));
        if (!connected && err==ESP_ERR_NOT_FOUND) break;
        if (attempt<ATTEMPTS) vTaskDelay(pdMS_TO_TICKS(1000*attempt));
    }
    clock_net_off();
    if (err!=ESP_OK) {
        if (connected) prompt("NTPTIME");
        return false;
    }
    saved.time_valid=true;
    saved.offline=false;
    saved.pending=next_slot(time(NULL));
    prompt("SYNCOK");
    return true;
}

enum setup_step { MODE, PERIOD, HOUR, TENS, ONES };

static esp_err_t speak_value(enum setup_step step, unsigned value)
{
    char name[32];
    switch (step) {
        case MODE: return say(value ? "MANUAL" : "APMODE");
        case PERIOD: return say(value ? "PM" : "AM");
        case HOUR: snprintf(name,sizeof(name),"/tf/VOICE/TIME/H%02u.WAV",value+1); break;
        default: snprintf(name,sizeof(name),"/tf/VOICE/SYS/D%u.WAV",value); break;
    }
    return clock_play_wav(name);
}

static bool setup_playable(esp_err_t err)
{
    if (err==ESP_OK || err==ESP_ERR_NOT_FINISHED) return true;
    log_error("setup audio",err);
    log_error("embedded card alert",clock_play_wav_buffer(card_error_start,card_error_end-card_error_start));
    return false;
}

static bool setup_clock(void)
{
    static const char *const labels[]={"MENU","PERIOD","SETHOUR","TENS","ONES"};
    static const unsigned choices[]={2,2,12,6,10};
    unsigned values[]={0,0,0,0,0};
    enum setup_step step=saved.offline ? PERIOD : MODE;
    bool entering=true;
    while (true) {
        esp_err_t err=entering ? say(labels[step]) : ESP_OK;
        if (!setup_playable(err)) return false;
        if (err==ESP_OK) err=speak_value(step,values[step]);
        if (!setup_playable(err)) return false;
        bool held;
        err=clock_key_gesture(err==ESP_ERR_NOT_FINISHED,&held,NULL,true,NULL);
        if (err!=ESP_OK) { log_error("setup key",err); return false; }
        entering=held;
        if (!held) { values[step]=(values[step]+1)%choices[step]; continue; }
        if (step==MODE && !values[MODE]) {
            err=clock_net_provision(announce_hotspot);
            clock_net_off();
            if (err==ESP_OK) {
                prompt("SAVED");
                clock_net_hours(&saved.wake_hour,&saved.sleep_hour);
                if (try_sync()) return true;
            } else if (err!=ESP_ERR_INVALID_STATE) log_error("provision",err);
            continue;
        }
        if (step==MODE) { saved.offline=true; clock_net_off(); }
        if (step!=ONES) { ++step; continue; }
        int hour=(values[HOUR]+1)%12 + 12*values[PERIOD];
        int minute=10*values[TENS]+values[ONES];
        struct tm local={.tm_year=124,.tm_mon=0,.tm_mday=1,.tm_hour=hour,.tm_min=minute,.tm_isdst=-1};
        struct timeval tv={.tv_sec=mktime(&local)};
        if (tv.tv_sec==(time_t)-1 || settimeofday(&tv,NULL)) {
            ESP_LOGE(TAG,"Could not set local clock"); return false;
        }
        saved.pending=next_slot(tv.tv_sec);
        saved.time_valid=true;
        prompt("TIMEDONE");
        log_error("selected time",clock_speak_minute(hour,minute));
        return true;
    }
}

static void mute_until_tomorrow(void)
{
    time_t now=time(NULL);
    struct tm day;
    localtime_r(&now,&day);
    ++day.tm_mday;
    day.tm_hour=saved.wake_hour;
    day.tm_min=day.tm_sec=0;
    saved.pending=mktime(&day);
    saved.muted=true;
    static const char *const clips[]={"MUTE1","MUTE2","MUTE3","MUTE4"};
    prompt(clips[esp_random()%4]);
}

static bool play_music(const char *query, bool continuous)
{
    esp_err_t err;
    bool pressed;
    do {
        err=clock_play_music(saved.last_song,query,&pressed);
    } while (continuous && err==ESP_OK);
    if (err!=ESP_OK && err!=ESP_ERR_NOT_FINISHED) {
        log_error("music",err);
        prompt("NOMUSIC");
    }
    saved.pending=next_slot(time(NULL));
    return pressed;
}

static bool next_click(void)
{
    int64_t until=esp_timer_get_time()+300000;
    while (gpio_get_level(PIN_KEY)) {
        if (esp_timer_get_time()>=until) return false;
        vTaskDelay(1);
    }
    return true;
}

static bool handle_key(void)
{
    bool long_press=false,two_seconds=false;
    time_t released_at=0;
    int64_t released_us=0;
    char input[64]="",reply[64]="";
    bool can_talk=saved.mic_present && !saved.offline;
    unsigned clicks=0;
    esp_err_t err;
    // Capture each press immediately; defer card mounting and speech until the gesture is known.
    do {
        err=can_talk ? clock_record_key(input,sizeof(input),&long_press,&released_at,
                                        &released_us,&two_seconds)
                     : clock_key_gesture(true,&long_press,&released_at,false,&two_seconds);
        if (err!=ESP_OK || long_press) break;
        ++clicks;
    } while (clicks<3 && next_click());
    if (!ensure_card()) return false;
    if (clicks==3) {
        ESP_LOGI(TAG,"Triple click: continuous shuffle");
        return play_music(NULL,true);
    }
    // Earlier clicks in a quick sequence were interrupted by the following press.
    if (long_press ? clicks==1 : clicks==2) saved.chat_next=!saved.chat_next;
    if (err!=ESP_OK) {
        log_error("record key",err);
        if (err==ESP_ERR_NOT_FOUND && long_press && two_seconds) mute_until_tomorrow();
        else if (err==ESP_ERR_NOT_FOUND && long_press) dialog_prompt(0);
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
        released_us=esp_timer_get_time()-30000;
    }
    if (!long_press) {
        bool due=clock_slot_due(released_at,saved.pending,saved.last);
        if (due) saved.last=saved.pending;
        struct tm local;
        localtime_r(&released_at,&local);
        err=saved.chat_next ? clock_chat(&saved.history) : clock_speak_minute(local.tm_hour,local.tm_min);
        saved.chat_next=!saved.chat_next;
        if (err!=ESP_ERR_NOT_FINISHED) log_error("click",err);
        return err==ESP_ERR_NOT_FINISHED;
    }
    if (!can_talk) {
        if (two_seconds) mute_until_tomorrow();
        else prompt(saved.mic_present ? "CHATDIS" : "NOMIC");
        return false;
    }
    err=clock_net_connect();
    ESP_LOGI(TAG,"release to STA result=%lld ms",(esp_timer_get_time()-released_us)/1000);
    if (err!=ESP_OK) {
        log_error("conversation STA",err); clock_net_off(); drop_temp(input); prompt("OFFLINE"); return false;
    }
    unsigned stage;
    clock_command_t command;
    char *query = NULL;
    err=clock_dialog(input,reply,sizeof(reply),&stage,&command,&query);
    drop_temp(input);
    if (command==CLOCK_RESYNC && err==ESP_OK) {
        err=clock_net_sync_time();
        clock_net_off();
        if (err!=ESP_OK) {
            log_error("voice time sync",err);
            prompt("NTPTIME");
            return false;
        }
        ESP_LOGI(TAG,"Voice time sync complete");
        saved.last=0;
        err=say("RESYNC");
        if (err!=ESP_ERR_NOT_FINISHED) {
            log_error("RESYNC",err);
            time_t now=time(NULL);
            struct tm local;
            localtime_r(&now,&local);
            err=clock_speak_minute(local.tm_hour,local.tm_min);
            if (err!=ESP_ERR_NOT_FINISHED) log_error("synced time",err);
        }
        saved.pending=next_slot(time(NULL));
        return err==ESP_ERR_NOT_FINISHED;
    }
    clock_net_off();
    if ((command==CLOCK_MUTE && err==ESP_OK) || (command==CLOCK_EMPTY && two_seconds)) {
        mute_until_tomorrow();
        return false;
    }
    if (command==CLOCK_MUSIC && err==ESP_OK) {
        bool pressed=play_music(query,false);
        free(query);
        return pressed;
    }
    bool interrupted=false;
    if (err==ESP_OK) {
        err=clock_play_reply(reply,released_us);
        interrupted=err==ESP_ERR_NOT_FINISHED;
        if (!interrupted) log_error("reply playback",err);
    }
    else {
        log_error("conversation",err);
        if (stage==1 && err!=ESP_ERR_NOT_FOUND) prompt("SVCFAIL");
        else dialog_prompt(stage);
    }
    drop_temp(reply);
    ESP_LOGI(TAG,"free heap=%lu minimum=%lu bytes",(unsigned long)esp_get_free_heap_size(),
             (unsigned long)esp_get_minimum_free_heap_size());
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

static bool usb_awake(void)
{
    int64_t now=esp_timer_get_time();
    // IDF initially assumes a host until the first few SOF checks have run.
    if (now>100000 && usb_serial_jtag_is_connected() && usb_until<now+5000000)
        usb_until=now+5000000;
    return now<usb_until;
}

static void maintenance(void)
{
    usb_until=esp_timer_get_time()+300000000;
    ESP_LOGI(TAG,"USB maintenance: ready for monitor or flash; release and press SW1 to exit");
    bool released=false;
    while (usb_awake()) {
        if (gpio_get_level(PIN_KEY)) released=true;
        else if (released) {
            vTaskDelay(pdMS_TO_TICKS(30));
            if (!gpio_get_level(PIN_KEY)) {
                while (!gpio_get_level(PIN_KEY)) vTaskDelay(pdMS_TO_TICKS(20));
                break;
            }
        }
        vTaskDelay(pdMS_TO_TICKS(50));
    }
    usb_until=esp_timer_get_time()+3000000;
}

static esp_sleep_wakeup_cause_t wait_until_event(void)
{
    clock_net_off();
    if (mounted) log_error("TF unmount",clock_card_unmount());
    mounted=false;
    clock_audio_idle();
    ESP_ERROR_CHECK(gpio_set_level(PIN_TF_CS,1));
    ESP_ERROR_CHECK(gpio_set_direction(PIN_TF_CS,GPIO_MODE_OUTPUT));
    if (usb_awake()) {
        ESP_LOGI(TAG,"USB awake: monitoring SW1 and clock without deep sleep");
        do {
            if ((!gpio_get_level(PIN_KEY))!=saved.waiting_release) return ESP_SLEEP_WAKEUP_GPIO;
            if (saved.time_valid && wall_us()+PREWAKE_US>=(int64_t)saved.pending*1000000)
                return ESP_SLEEP_WAKEUP_TIMER;
            vTaskDelay(pdMS_TO_TICKS(10));
        } while (usb_awake());
    }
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

static void run_cycle(esp_sleep_wakeup_cause_t cause, bool key_at_boot)
{
    bool key_wake=cause==ESP_SLEEP_WAKEUP_GPIO && !saved.waiting_release;
    bool release_only=cause==ESP_SLEEP_WAKEUP_GPIO && saved.waiting_release;
    // A high-level wake already witnessed release, even if SW1 is down again by boot.
    if (release_only) saved.waiting_release=false;
    if (release_only && gpio_get_level(PIN_KEY) &&
        (!saved.time_valid || wall_us()+PREWAKE_US<(int64_t)saved.pending*1000000)) {
        return;
    }
    bool key=key_wake || (!saved.waiting_release && !gpio_get_level(PIN_KEY));
    while (saved.muted) {
        time_t now=time(NULL);
        if (key || (!saved.waiting_release && !gpio_get_level(PIN_KEY))) {
            saved.muted=false;
            saved.waiting_release=!gpio_get_level(PIN_KEY);
            saved.pending=next_slot(now);
            return;
        }
        if (now>=saved.pending) { saved.muted=false; break; }
        if (wall_us()+PREWAKE_US<(int64_t)saved.pending*1000000) return;
        vTaskDelay(1);
    }
    if (cause==ESP_SLEEP_WAKEUP_TIMER && !key && saved.time_valid) {
        time_t now=time(NULL);
        if (saved.pending<=now && !clock_slot_due(now,saved.pending,saved.last)) {
            saved.pending=next_slot(now);
            if (wall_us()+PREWAKE_US+250000<(int64_t)saved.pending*1000000) {
                return;
            }
        }
    }
    // On a GPIO wake do not lose the start of the hold to a slow FAT mount.
    if ((!saved.time_valid || !key) && !ensure_card()) {
        saved.time_valid=false;
        saved.waiting_release=!gpio_get_level(PIN_KEY);
        return;
    }
    if (!saved.mic_checked) {
        esp_err_t probe=clock_detect_mic(&saved.mic_present);
        log_error("microphone probe",probe);
        saved.mic_checked=true;
        ESP_LOGI(TAG,"Microphone %s",saved.mic_present ? "detected" : "disabled");
    }
    if (!saved.time_valid) {
        clock_net_hours(&saved.wake_hour,&saved.sleep_hour);
        // A recovery key wakes the menu; it is not also a selection or a voice command.
        if (key && !gpio_get_level(PIN_KEY)) {
            bool held;
            if (clock_key_gesture(true,&held,NULL,false,NULL)!=ESP_OK) {
                saved.waiting_release=true; return;
            }
        }
        key=false;
        bool synced=false;
        if (!saved.offline && !saved.attempted_sync && !key_at_boot) {
            saved.attempted_sync=true;
            synced=try_sync();
        }
        if (!synced && !setup_clock()) {
            saved.waiting_release=!gpio_get_level(PIN_KEY); return;
        }
    }
    esp_err_t err;
    for (;;) {
        if (key) {
            key=handle_key();
            saved.waiting_release=!key && !gpio_get_level(PIN_KEY);
            if (saved.muted) return;
            if (key) continue;
        }
        time_t now=time(NULL);
        if (!saved.time_valid) break;
        if (clock_slot_due(now,saved.pending,saved.last)) {
            saved.last=saved.pending;
            err=clock_announce(saved.pending,saved.sleep_hour,&saved.history);
            if (err==ESP_ERR_NOT_FINISHED && !saved.waiting_release) key=true;
            else log_error("scheduled voice",err);
            if (key) continue;
        }
        if (saved.pending<=now || saved.pending<=saved.last) saved.pending=next_slot(now);
        if (!saved.waiting_release && !gpio_get_level(PIN_KEY)) { key=true; continue; }
        if (saved.pending<=0) {saved.time_valid=false;ESP_LOGE(TAG,"No valid next RTC slot");break;}
        int64_t wait=(int64_t)saved.pending*1000000-wall_us();
        if (wait>PREWAKE_US+250000) break;
        // The pre-wake window is spent awake without radios. Do not speak early.
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

void app_main(void)
{
    esp_sleep_wakeup_cause_t cause=esp_sleep_get_wakeup_cause();
    bool resumed=esp_reset_reason()==ESP_RST_DEEPSLEEP && saved.version==RTC_VERSION && saved.crc==checksum();
    if (!resumed) memset(&saved,0,sizeof(saved));
    setenv("TZ","CST-8",1); tzset();
    pins_ready();
    bool key_at_boot=!resumed && !gpio_get_level(PIN_KEY);
    if (!resumed || cause==ESP_SLEEP_WAKEUP_GPIO) usb_until=esp_timer_get_time()+3000000;
    if (!resumed && !board_led_off()) ESP_LOGW(TAG,"Board LED shutdown failed");
    if (key_at_boot) {
        while (!gpio_get_level(PIN_KEY) && esp_timer_get_time()<usb_until)
            vTaskDelay(pdMS_TO_TICKS(10));
        if (!gpio_get_level(PIN_KEY)) {
            maintenance();
            key_at_boot=false;
        }
    }
    for (;;) {
        run_cycle(cause,key_at_boot);
        key_at_boot=false;
        cause=wait_until_event();
    }
}
