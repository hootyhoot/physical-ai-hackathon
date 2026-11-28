#include <math.h>
#include <stdio.h>

#include "sensors.h"
#include "bsp/esp_mosaico.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define SAMPLE_MS        100
#define WINDOW_SAMPLES   50
#define MOVING_JERK_G    0.015f

static const char *TAG = "motion";

static void motion_task(void *arg)
{
    const bsp_imu_config_t cfg = BSP_IMU_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(bsp_imu_init());
    ESP_ERROR_CHECK(bsp_imu_start(&cfg));
    vTaskDelay(pdMS_TO_TICKS(200));

    float prev = 1.0f;
    while (true) {
        float sum = 0.0f;
        int n = 0;
        for (int i = 0; i < WINDOW_SAMPLES; i++) {
            float x = 0, y = 0, z = 0;
            if (bsp_imu_get_accel(&x, &y, &z) == ESP_OK) {
                float mag = sqrtf(x * x + y * y + z * z);
                sum += fabsf(mag - prev);
                prev = mag;
                n++;
            }
            vTaskDelay(pdMS_TO_TICKS(SAMPLE_MS));
        }
        float score = n ? sum / n : 0.0f;
        char body[96];
        snprintf(body, sizeof(body), "{\"type\":\"motion\",\"moving\":%s,\"score\":%.4f}",
                 score > MOVING_JERK_G ? "true" : "false", score);
        ESP_LOGI(TAG, "%s", body);
        events_post(body);
    }
}

void motion_start(void)
{
    xTaskCreate(motion_task, "motion", 6144, NULL, 5, NULL);
}
