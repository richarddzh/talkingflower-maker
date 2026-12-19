#include "clock_schedule.h"
#include "clock_media.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include "esp_random.h"
#include "mbedtls/sha256.h"
#include "cJSON.h"

enum { OPEN, TAIL };
typedef struct { int kind, id, gate; uint32_t hours; const char *path; } clip_t;
typedef struct { char prefix[3]; uint32_t base, full; } chat_pool_t;
#include "voice_catalog.inc"
enum { CLIP_COUNT = sizeof(clips)/sizeof(clips[0]) };
_Static_assert(sizeof(pools)/sizeof(pools[0]) == CHAT_GROUPS, "RTC history must match chat groups");

esp_err_t clock_check_voice_pack(voice_history_t *history)
{
    FILE *f=fopen("/tf/VOICE/INDEX.JSN","rb");
    if (!f) return ESP_ERR_NOT_FOUND;
    // The pack writer places the small metadata object before its (much larger) clips array.
    char prefix[512];
    size_t n=fread(prefix,1,sizeof(prefix)-1,f);
    bool ok=!ferror(f);
    if (fclose(f)!=0 || !ok) return ESP_FAIL;
    prefix[n]=0;
    char *key=strstr(prefix,"\"clips\"");
    if (!key) return ESP_ERR_INVALID_RESPONSE;
    *key=0;
    char *comma=strrchr(prefix,',');
    if (!comma) return ESP_ERR_INVALID_RESPONSE;
    strcpy(comma,"}");
    cJSON *meta=cJSON_Parse(prefix);
    if (!meta) return ESP_ERR_INVALID_RESPONSE;
    const char *voice=cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(meta,"speaker"));
    const char *resource=cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(meta,"resource"));
    ok=voice && !strcmp(voice,"S_yOMisdm22") && resource && !strcmp(resource,"seed-icl-2.0") &&
       cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(meta,"version"))==2 &&
       cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(meta,"hotspot"))==1 &&
       cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(meta,"rate"))==16000 &&
       cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(meta,"channels"))==1 &&
       cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(meta,"bits"))==16;
    const cJSON *extra=cJSON_GetObjectItemCaseSensitive(meta,"chat_extra");
    if (extra && cJSON_GetNumberValue(extra)!=120) ok=false;
    if (ok && history->expanded!=(extra!=NULL))
        *history=(voice_history_t){.expanded=extra!=NULL};
    cJSON_Delete(meta);
    return ok ? ESP_OK : ESP_ERR_INVALID_RESPONSE;
}

time_t clock_next_slot(time_t now, unsigned wake, unsigned sleep)
{
    struct tm day;
    localtime_r(&now, &day);
    day.tm_sec=0;
    day.tm_isdst=-1;
    unsigned elapsed=(day.tm_hour+24-wake)%24;
    if (elapsed>=(sleep+24-wake)%24) {
        if ((unsigned)day.tm_hour>=wake) ++day.tm_mday;
        day.tm_hour=wake;
        day.tm_min=0;
    } else {
        day.tm_min=day.tm_min<30 ? 30 : 60;
    }
    return mktime(&day);
}

bool clock_slot_due(time_t now, time_t slot, time_t last)
{
    return slot > 0 && slot > last && now >= slot && now-slot <= 15;
}

static bool available(const char *path)
{
    return clock_probe_wav(path)==ESP_OK;
}

static const clip_t *pick(int kind, int hour, int opening, int avoid)
{
    const clip_t *candidate=NULL, *repeat=NULL;
    unsigned n=0;
    for (unsigned i=0; i<CLIP_COUNT; ++i) {
        const clip_t *c=&clips[i];
        if (c->kind!=kind || !(c->hours&(1u<<hour)) || (c->gate && c->gate!=opening)) continue;
        if (c->id==avoid) { repeat=c; continue; }
        if (esp_random()%++n==0) candidate=c;
    }
    return candidate ? candidate : repeat;
}

static unsigned pick_bit(uint32_t mask)
{
    unsigned skip=esp_random() % __builtin_popcount(mask);
    while (skip--) mask &= mask-1;
    return __builtin_ctz(mask);
}

esp_err_t clock_chat(voice_history_t *h)
{
    unsigned remaining=0;
    for (unsigned i=0;i<CHAT_GROUPS;++i)
        if (h->expanded ? pools[i].full : pools[i].base) remaining|=1u<<i;
    unsigned prev=h->last_group ? 1u<<(h->last_group-1) : 0;
    while (remaining) {
        unsigned eligible=(remaining & ~prev) ? remaining & ~prev : remaining;
        unsigned mask=eligible & ~h->groups;
        if (!mask) { h->groups=0; mask=eligible; }
        unsigned group=pick_bit(mask);
        remaining &= ~(1u<<group);
        const chat_pool_t *pool=&pools[group];
        uint32_t possible=h->expanded ? pool->full : pool->base;
        uint32_t last=h->last_chat[group] ? 1u<<(h->last_chat[group]-1) : 0;
        while (possible) {
            uint32_t choices=possible & ~h->used_chat[group];
            // Missing files may be the only unused IDs. Recycle good clips this turn.
            if (!choices) { h->used_chat[group]=0; choices=possible; }
            if (choices & ~last) choices &= ~last;
            unsigned bit=pick_bit(choices);
            possible &= ~(1u<<bit);
            char path[40];
            snprintf(path,sizeof(path),"/tf/VOICE/CHAT/%s%02u.WAV",pool->prefix,bit+1);
            bool valid;
            esp_err_t err=clock_play_candidate(path,&valid);
            if (!valid) continue;
            if (err==ESP_OK) {
                h->last_group=group+1; h->groups|=1u<<group;
                h->last_chat[group]=bit+1; h->used_chat[group]|=1u<<bit;
            }
            return err;
        }
    }
    return ESP_ERR_NOT_FOUND;
}

static esp_err_t numbered_path(char *out, size_t cap, const char *fmt, int n)
{
    int len=snprintf(out,cap,fmt,n);
    return len>0 && len<(int)cap ? ESP_OK : ESP_ERR_INVALID_SIZE;
}

// Each digest line is bounded and generated locally; only a verified complete
// correction is played from RAM so card removal cannot leave just the wrong hour.
static void *load_fix(const char *path, size_t *bytes)
{
    FILE *sum=fopen("/tf/VOICE/HASHES.SUM","rb");
    if (!sum) return NULL;
    char line[128], hex[65], name[48], expected[65]="";
    while (fgets(line,sizeof(line),sum))
        if (sscanf(line,"%64[0-9a-f] %47s",hex,name)==2 && strlen(hex)==64 && !strcmp(name,path+3)) {
            memcpy(expected,hex,65); break;
        }
    fclose(sum);
    struct stat s;
    if (!expected[0] || stat(path,&s)!=0 || s.st_size<46 || s.st_size>256*1024) return NULL;
    FILE *f=fopen(path,"rb"); if (!f) return NULL;
    size_t n=(size_t)s.st_size;
    void *buf=malloc(n);
    bool ok=buf && fread(buf,1,n,f)==n && fgetc(f)==EOF && !ferror(f);
    if (fclose(f)!=0) ok=false;
    unsigned char sha[32];
    if (!ok || mbedtls_sha256(buf,n,sha,0)!=0) { free(buf); return NULL; }
    for (unsigned i=0;i<32;++i) snprintf(hex+i*2,3,"%02x",(unsigned)sha[i]);
    if (strcmp(hex,expected)!=0) { free(buf); return NULL; }
    *bytes=n; return buf;
}

esp_err_t clock_speak_minute(int hour, int minute)
{
    char h[32], m[32];
    numbered_path(h,sizeof(h),"/tf/VOICE/TIME/H%02d.WAV",(hour+11)%12+1);
    numbered_path(m,sizeof(m),"/tf/VOICE/TIME/M%02d.WAV",minute);
    const char *parts[]={hour>=18 ? "/tf/VOICE/SYS/EVE.WAV" : hour>12 ? "/tf/VOICE/SYS/PM.WAV" :
                         hour==12 ? "/tf/VOICE/SYS/NOON.WAV" : NULL,h,m};
    for (unsigned i=0;i<3;i++) if (parts[i] && !available(parts[i])) return ESP_ERR_NOT_FOUND;
    for (unsigned i=0;i<3;i++) if (parts[i]) {
        esp_err_t err=clock_play_wav(parts[i]);
        if (err!=ESP_OK) return err;
    }
    return ESP_OK;
}

esp_err_t clock_announce(time_t at, unsigned sleep, voice_history_t *h)
{
    struct tm t;
    localtime_r(&at,&t);
    int hour=t.tm_hour;
    if (t.tm_min==30) return clock_chat(h);
    if (t.tm_min!=0) return ESP_ERR_INVALID_ARG;
    const char *sequence[3]; int n=0;
    char a[40],fix[40];
    const clip_t *op=NULL,*tail=NULL;
    void *held=NULL; size_t held_size=0;
    if (esp_random()%3) op=pick(OPEN,hour,0,h->last_open);
    if (op && available(op->path)) sequence[n++]=op->path;
    else op=NULL;
    numbered_path(a,sizeof(a),"/tf/VOICE/HOUR/H%02d.WAV",(hour+11)%12+1);
    int core=n; sequence[n++]=a;
    if (hour>=10 && hour<=16 && !h->last_fix && esp_random()%8==0) {
        numbered_path(fix,sizeof(fix),"/tf/VOICE/FIX/F%02d.WAV",hour);
        held=load_fix(fix,&held_size);
    }
    int tail_hour=(unsigned)hour==sleep ? 23 : hour;
    if (tail_hour>=7 && (hour!=23 || sleep==23)) {
        tail=pick(TAIL,tail_hour,op?op->id:0,h->last_tail[tail_hour-7]);
        if (tail && !available(tail->path)) tail=NULL;
        if (!tail) {
            for (unsigned i=0;i<CLIP_COUNT;++i) {
                const clip_t *v=&clips[i];
                if (v->kind==TAIL && !v->gate && (v->hours&(1u<<tail_hour)) && available(v->path)) {tail=v;break;}
            }
        }
        if (tail) sequence[n++]=tail->path;
    }
    esp_err_t err=ESP_OK;
    if (!available(sequence[core])) err=ESP_ERR_NOT_FOUND;
    for (int i=0;err==ESP_OK && i<n;++i) {
        if (i==core) h->last_fix=held!=NULL;
        err=i==core && held ? clock_play_wav_buffer(held,held_size) : clock_play_wav(sequence[i]);
    }
    free(held);
    if (err!=ESP_OK) return err;
    if (op) h->last_open=op->id;
    if (tail) h->last_tail[tail_hour-7]=tail->id;
    return ESP_OK;
}
