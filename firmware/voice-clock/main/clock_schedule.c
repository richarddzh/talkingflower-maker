#include "clock_schedule.h"
#include "clock_media.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include "esp_random.h"
#include "mbedtls/sha256.h"
#include "cJSON.h"

enum { OPEN, TAIL, CHAT };
typedef struct { int kind, group, id, gate; uint32_t hours; const char *path; } clip_t;
static const clip_t clips[] = {
#include "voice_catalog.inc"
};
enum { CLIP_COUNT = sizeof(clips)/sizeof(clips[0]) };

esp_err_t clock_check_voice_pack(void)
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
       cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(meta,"rate"))==16000 &&
       cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(meta,"channels"))==1 &&
       cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(meta,"bits"))==16;
    cJSON_Delete(meta);
    return ok ? ESP_OK : ESP_ERR_INVALID_RESPONSE;
}

time_t clock_next_slot(time_t now)
{
    struct tm day;
    localtime_r(&now, &day);
    // The following two calendar dates cover the 23:00 -> next-day 07:00 gap.
    for (int delta = 0; delta <= 1; ++delta) {
        for (int h = 7; h <= 23; ++h) {
            for (int m = 0; m <= (h == 23 ? 0 : 30); m += 30) {
                struct tm t = day;
                t.tm_mday += delta; t.tm_hour = h; t.tm_min = m; t.tm_sec = 0; t.tm_isdst = -1;
                time_t slot = mktime(&t);
                if (slot > now) return slot;
            }
        }
    }
    return (time_t)-1;
}

bool clock_slot_due(time_t now, time_t slot, time_t last)
{
    return slot > 0 && slot > last && now >= slot && now-slot <= 15;
}

static bool available(const char *path)
{
    return clock_probe_wav(path)==ESP_OK;
}

static const clip_t *pick(int kind, int hour, int opening, int group, int avoid, unsigned used)
{
    const clip_t *candidate=NULL, *repeat=NULL;
    unsigned n=0;
    for (unsigned i=0; i<CLIP_COUNT; ++i) {
        const clip_t *c=&clips[i];
        if (c->kind!=kind || (kind==CHAT ? c->group!=group || c->id>8 || (used&(1u<<(c->id-1)))
                                        : !(c->hours&(1u<<hour)) || (c->gate && c->gate!=opening))) continue;
        if (c->id==avoid) { repeat=c; continue; }
        if (esp_random()%++n==0) candidate=c;
    }
    return candidate ? candidate : repeat;
}

static esp_err_t chat(voice_history_t *h)
{
    unsigned tried=0;
    for (int i=0;i<6;++i) {
        unsigned mask=(0x3fu & ~h->groups) & ~tried;
        if (!mask) { h->groups=0; mask=0x3fu & ~tried; }
        unsigned prev=h->last_group ? 1u<<(h->last_group-1) : 0;
        if (mask & ~prev) mask &= ~prev;
        int group=0; unsigned count=0;
        for (int g=0;g<6;g++) if ((mask&(1u<<g)) && esp_random()%++count==0) group=g;
        tried |= 1u<<group;
        const clip_t *c=pick(CHAT,0,0,group,h->last_chat[group],h->used_chat[group]);
        if (!c) { h->used_chat[group]=0; c=pick(CHAT,0,0,group,h->last_chat[group],0); }
        if (!c) continue;
        // Distinguish a missing asset from audio/driver failure: never retry a partial playback.
        unsigned unavailable=0;
        while (c && !available(c->path)) {
            unavailable |= 1u<<(c->id-1);
            c=pick(CHAT,0,0,group,h->last_chat[group],h->used_chat[group]|unavailable);
        }
        if (!c) continue;
        esp_err_t err=clock_play_wav(c->path);
        if (err==ESP_OK) {
            h->last_group=group+1; h->groups|=1u<<group;
            h->last_chat[group]=c->id; h->used_chat[group]|=1u<<(c->id-1);
        }
        return err;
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
    const char *parts[]={hour>=18 ? "/tf/VOICE/SYS/EVE.WAV" : hour>=12 ? "/tf/VOICE/SYS/PM.WAV" : NULL,h,m};
    for (unsigned i=0;i<3;i++) if (parts[i] && !available(parts[i])) return ESP_ERR_NOT_FOUND;
    for (unsigned i=0;i<3;i++) if (parts[i]) {
        esp_err_t err=clock_play_wav(parts[i]);
        if (err!=ESP_OK) return err;
    }
    return ESP_OK;
}

esp_err_t clock_announce(time_t at, bool clicked, bool overlaps_slot, voice_history_t *h)
{
    struct tm t;
    localtime_r(&at,&t);
    int hour=t.tm_hour;
    if (!clicked && (hour<7 || hour>23 || (t.tm_min!=0 && (t.tm_min!=30 || hour==23)))) return ESP_ERR_INVALID_ARG;
    if (!clicked && t.tm_min==30) return chat(h);
    const char *sequence[3]; int n=0;
    char a[40],fix[40];
    const clip_t *op=NULL,*tail=NULL;
    void *held=NULL; size_t held_size=0; int core=-1;
    if (!clicked) {
        if (esp_random()%3) op=pick(OPEN,hour,0,0,h->last_open,0);
        if (op && available(op->path)) sequence[n++]=op->path;
        else op=NULL;
        numbered_path(a,sizeof(a),"/tf/VOICE/HOUR/H%02d.WAV",(hour+11)%12+1);
        core=n; sequence[n++]=a;
        if (hour>=10 && hour<=16 && !h->last_fix && esp_random()%8==0) {
            numbered_path(fix,sizeof(fix),"/tf/VOICE/FIX/F%02d.WAV",hour);
            held=load_fix(fix,&held_size);
        }
    }
    if (!clicked || (overlaps_slot && t.tm_min==0 && (hour==7 || hour==23))) {
        tail=pick(TAIL,hour,op?op->id:0,0,h->last_tail[hour-7],0);
        if (tail && !available(tail->path)) tail=NULL;
        if (!tail) {
            for (unsigned i=0;i<CLIP_COUNT;++i) {
                const clip_t *v=&clips[i];
                if (v->kind==TAIL && !v->gate && (v->hours&(1u<<hour)) && available(v->path)) {tail=v;break;}
            }
        }
        if (!tail) {free(held);return ESP_ERR_NOT_FOUND;}
        sequence[n++]=tail->path;
    }
    esp_err_t err=ESP_OK;
    for (int i=0;i<n;++i) if (!available(sequence[i])) err=ESP_ERR_NOT_FOUND;
    if (err==ESP_OK && clicked) err=clock_speak_minute(hour,t.tm_min);
    for (int i=0;err==ESP_OK && i<n;++i) {
        if (i==core) h->last_fix=held!=NULL;
        err=i==core && held ? clock_play_wav_buffer(held,held_size) : clock_play_wav(sequence[i]);
    }
    free(held);
    if (err!=ESP_OK) return err;
    if (op) h->last_open=op->id;
    if (tail) h->last_tail[hour-7]=tail->id;
    return clicked ? chat(h) : ESP_OK;
}
