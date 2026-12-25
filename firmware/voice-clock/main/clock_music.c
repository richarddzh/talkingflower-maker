#include "clock_music.h"

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cJSON.h"

enum { TOKEN_BYTES = 2048 };
struct music_index {
    FILE *file;
    int delimiter;
    char token[TOKEN_BYTES + 3];
    uint32_t *query;
    uint16_t *row;
    unsigned length;
};

// Pack each UTF-8 character into one comparison unit, not one edit per byte.
static uint32_t next_char(const char **cursor)
{
    const unsigned char *p = (const unsigned char *)*cursor;
    while (*p) {
        const unsigned char *start = p;
        uint32_t c = *p++;
        while ((*p & 0xc0) == 0x80) c = (c << 8) | *p++;
        *cursor = (const char *)p;
        if (c <= 32 || (c < 128 && strchr(".,!?;:'\"()-_/", c))) continue;
        if (p-start == 3 && strstr("，。！？；：、…“”‘’（）　《》【】—",
                                    (char[]){start[0],start[1],start[2],0})) continue;
        return c >= 'A' && c <= 'Z' ? c + 'a' - 'A' : c;
    }
    return 0;
}

static unsigned distance_to_title(music_index_t *idx, const char *title)
{
    uint16_t *row = idx->row;
    unsigned best = idx->length;
    for (unsigned i = 0; i <= idx->length; ++i) row[i] = i;
    // row[0] stays zero: a match can start anywhere in the artist or title.
    for (uint32_t c; best && (c = next_char(&title)); ) {
        unsigned diagonal = 0;
        for (unsigned i = 1; i <= idx->length; ++i) {
            unsigned cost = diagonal + (idx->query[i-1] != c);
            diagonal = row[i];
            if (diagonal + 1 < cost) cost = diagonal + 1;
            if (row[i-1] + 1u < cost) cost = row[i-1] + 1u;
            row[i] = cost;
        }
        if (row[idx->length] < best) best = row[idx->length];
    }
    return best;
}

static int nonspace(FILE *file)
{
    int c;
    do c = fgetc(file); while (c == ' ' || c == '\n' || c == '\r' || c == '\t');
    return c;
}

void music_index_close(music_index_t *idx)
{
    if (!idx) return;
    if (idx->file) fclose(idx->file);
    free(idx->query);
    free(idx->row);
    free(idx);
}

esp_err_t music_index_open(const char *path, const char *query, music_index_t **out)
{
    *out = NULL;
    const char *p = query;
    if (!p || !next_char(&p)) return ESP_OK;
    music_index_t *idx = calloc(1, sizeof(*idx));
    if (!idx) return ESP_ERR_NO_MEM;
    idx->file = fopen(path, "rb");
    if (!idx->file) {
        esp_err_t err = errno == ENOENT ? ESP_ERR_NOT_FOUND : ESP_FAIL;
        music_index_close(idx);
        return err;
    }
    int c = nonspace(idx->file);
    if (c == 0xef && fgetc(idx->file) == 0xbb && fgetc(idx->file) == 0xbf) c = nonspace(idx->file);
    if (c != '{') {
        music_index_close(idx);
        return ESP_ERR_INVALID_RESPONSE;
    }
    idx->delimiter = c;
    idx->query = malloc(strlen(query) * sizeof(*idx->query));
    if (idx->query) {
        for (uint32_t ch; (ch = next_char(&query)); ) idx->query[idx->length++] = ch;
        idx->row = malloc((idx->length + 1) * sizeof(*idx->row));
    }
    if (!idx->row) {
        music_index_close(idx);
        return ESP_ERR_NO_MEM;
    }
    *out = idx;
    return ESP_OK;
}

// Read just one quoted token. cJSON handles JSON escapes and Unicode surrogate pairs.
static esp_err_t read_string(music_index_t *idx, int first, cJSON **value)
{
    if (first != '"') return ESP_ERR_INVALID_RESPONSE;
    idx->token[0] = '"';
    bool escaped = false;
    for (size_t n = 1; n < sizeof(idx->token)-1; ++n) {
        int c = fgetc(idx->file);
        if (c < 32) return ESP_ERR_INVALID_RESPONSE;
        idx->token[n] = c;
        if (!escaped && c == '"') {
            idx->token[n+1] = 0;
            *value = cJSON_ParseWithOpts(idx->token, NULL, true);
            return *value ? ESP_OK : ESP_ERR_INVALID_RESPONSE;
        }
        escaped = !escaped && c == '\\';
    }
    return ESP_ERR_INVALID_SIZE;
}

esp_err_t music_index_next(music_index_t *idx, char name[CLOCK_SONG_NAME], unsigned *score)
{
    FILE *file = idx->file;
    int c = nonspace(file);
    if (idx->delimiter == '{' && c == '}') {
        idx->delimiter = '}';
        c = nonspace(file);
    }
    if (idx->delimiter == '}') return c == EOF && !ferror(file) ? ESP_ERR_NOT_FOUND : ESP_ERR_INVALID_RESPONSE;
    cJSON *key = NULL, *title = NULL;
    esp_err_t err = read_string(idx, c, &key);
    if (err == ESP_OK && nonspace(file) != ':') err = ESP_ERR_INVALID_RESPONSE;
    if (err == ESP_OK) err = read_string(idx, nonspace(file), &title);
    if (err == ESP_OK) {
        idx->delimiter = nonspace(file);
        if (idx->delimiter != ',' && idx->delimiter != '}') err = ESP_ERR_INVALID_RESPONSE;
    }
    name[0] = 0;
    if (err == ESP_OK) {
        const char *filename = key->valuestring, *text = title->valuestring;
        size_t len = strlen(filename);
        if (len && len < CLOCK_SONG_NAME && !strpbrk(filename, "/\\:") && next_char(&text)) {
            memcpy(name, filename, len+1);
            *score = distance_to_title(idx, title->valuestring);
        }
    }
    cJSON_Delete(key);
    cJSON_Delete(title);
    return err;
}
