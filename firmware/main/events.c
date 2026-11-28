#include <stdio.h>
#include <string.h>

#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "sdkconfig.h"
#include "sensors.h"

static const char *TAG = "events";

const char *net_ip_str(void)
{
    static char ip[16];
    esp_netif_t *n = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
    esp_netif_ip_info_t info;
    if (n && esp_netif_get_ip_info(n, &info) == ESP_OK) {
        snprintf(ip, sizeof(ip), IPSTR, IP2STR(&info.ip));
    } else {
        ip[0] = '\0';
    }
    return ip;
}

esp_err_t events_post(const char *json)
{
    char url[192];
    snprintf(url, sizeof(url), "%s/event", CONFIG_CAREBUDDY_SERVER_URL);
    esp_http_client_config_t cfg = {
        .url = url,
        .method = HTTP_METHOD_POST,
        .timeout_ms = 3000,
    };
    esp_http_client_handle_t c = esp_http_client_init(&cfg);
    if (!c) {
        return ESP_FAIL;
    }
    esp_http_client_set_header(c, "Content-Type", "application/json");
    esp_http_client_set_post_field(c, json, strlen(json));
    esp_err_t err = esp_http_client_perform(c);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "post failed: %s", esp_err_to_name(err));
    }
    esp_http_client_cleanup(c);
    return err;
}

void send_hello(void)
{
    char body[96];
    snprintf(body, sizeof(body), "{\"type\":\"hello\",\"ip\":\"%s\"}", net_ip_str());
    events_post(body);
}
