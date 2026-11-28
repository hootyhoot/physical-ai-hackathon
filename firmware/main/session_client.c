#include "session_client.h"

#include <stdio.h>
#include <string.h>

#include "cJSON.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "sdkconfig.h"

#define TAG "SESSION"
#define RESP_MAX 1024

typedef struct {
    char buf[RESP_MAX];
    int len;
} resp_t;

static esp_err_t on_http(esp_http_client_event_t *evt)
{
    resp_t *r = (resp_t *)evt->user_data;
    if (evt->event_id == HTTP_EVENT_ON_DATA && r && evt->data_len > 0) {
        int n = evt->data_len;
        if (r->len + n >= RESP_MAX) {
            n = RESP_MAX - 1 - r->len;
        }
        if (n > 0) {
            memcpy(r->buf + r->len, evt->data, n);
            r->len += n;
            r->buf[r->len] = '\0';
        }
    }
    return ESP_OK;
}

static esp_err_t post(const char *path, const char *body, resp_t *r)
{
    char url[256];
    snprintf(url, sizeof(url), "%s%s", CONFIG_CAREBUDDY_SERVER_URL, path);
    r->len = 0;
    r->buf[0] = '\0';
    esp_http_client_config_t cfg = {
        .url = url,
        .method = HTTP_METHOD_POST,
        .timeout_ms = 30000,
        .event_handler = on_http,
        .user_data = r,
    };
    esp_http_client_handle_t c = esp_http_client_init(&cfg);
    if (!c) {
        return ESP_FAIL;
    }
    esp_http_client_set_header(c, "Content-Type", "application/json");
    esp_http_client_set_post_field(c, body, strlen(body));
    esp_err_t err = esp_http_client_perform(c);
    int status = esp_http_client_get_status_code(c);
    esp_http_client_cleanup(c);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "POST %s failed: %s", path, esp_err_to_name(err));
        return err;
    }
    if (status != 200) {
        ESP_LOGW(TAG, "POST %s returned HTTP %d", path, status);
        return ESP_FAIL;
    }
    return ESP_OK;
}

static void copy_field(cJSON *root, const char *key, char *dst, size_t size)
{
    cJSON *item = cJSON_GetObjectItem(root, key);
    if (cJSON_IsString(item) && item->valuestring) {
        snprintf(dst, size, "%s", item->valuestring);
    } else {
        dst[0] = '\0';
    }
}

esp_err_t session_client_start(session_t *s)
{
    resp_t r;
    esp_err_t err = post("/session/start", "{}", &r);
    if (err != ESP_OK) {
        return err;
    }
    cJSON *root = cJSON_Parse(r.buf);
    if (!root) {
        ESP_LOGW(TAG, "bad JSON from server");
        return ESP_FAIL;
    }
    copy_field(root, "channel", s->channel, sizeof(s->channel));
    copy_field(root, "uid", s->uid, sizeof(s->uid));
    copy_field(root, "agent_uid", s->agent_uid, sizeof(s->agent_uid));
    copy_field(root, "conversation_id", s->conversation_id, sizeof(s->conversation_id));
    cJSON_Delete(root);
    if (s->channel[0] == '\0' || s->uid[0] == '\0') {
        ESP_LOGW(TAG, "server response missing channel/uid");
        return ESP_FAIL;
    }
    return ESP_OK;
}

esp_err_t session_client_stop(const session_t *s)
{
    (void)s;
    resp_t r;
    return post("/session/stop", "{}", &r);
}
