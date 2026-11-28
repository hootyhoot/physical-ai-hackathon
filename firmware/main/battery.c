#include <stdio.h>

#include "sensors.h"
#include "bsp/esp_mosaico.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define BATTERY_PERIOD_MS 60000
#define CHARGING_MIN_MA   5

static const char *TAG = "battery";

static void battery_task(void *arg)
{
    while (bsp_battery_init() != ESP_OK) {
        ESP_LOGW(TAG, "gauge init failed, retrying");
        vTaskDelay(pdMS_TO_TICKS(2000));
    }
    while (true) {
        bsp_battery_status_t st;
        if (bsp_battery_read(&st) == ESP_OK) {
            bool charging = st.current_ma > CHARGING_MIN_MA;
            char body[96];
            snprintf(body, sizeof(body), "{\"type\":\"battery\",\"pct\":%u,\"charging\":%s}",
                     (unsigned)st.state_of_charge, charging ? "true" : "false");
            ESP_LOGI(TAG, "%s current_ma=%d mv=%d", body, (int)st.current_ma, (int)st.voltage_mv);
            events_post(body);
        }
        vTaskDelay(pdMS_TO_TICKS(BATTERY_PERIOD_MS));
    }
}

void battery_start(void)
{
    xTaskCreate(battery_task, "battery", 6144, NULL, 4, NULL);
}
