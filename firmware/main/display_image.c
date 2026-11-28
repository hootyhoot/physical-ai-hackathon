#include "bsp/esp_mosaico.h"
#include "esp_log.h"
#include "lvgl.h"
#include "sensors.h"

static const char *TAG = "display_image";

extern const uint8_t screen_image_start[] asm("_binary_screen_image_rgb565_start");

static const lv_image_dsc_t s_image = {
    .header = {
        .magic = LV_IMAGE_HEADER_MAGIC,
        .cf = LV_COLOR_FORMAT_RGB565,
        .w = 480,
        .h = 480,
        .stride = 480 * 2,
    },
    .data_size = 480 * 480 * 2,
    .data = screen_image_start,
};

void display_image_start(void)
{
    lv_display_t *display = bsp_display_start();
    if (display == NULL) {
        ESP_LOGE(TAG, "Display start failed");
        return;
    }
    if (!bsp_display_lock(-1)) {
        ESP_LOGE(TAG, "LVGL lock failed");
        return;
    }
    lv_obj_t *img = lv_image_create(lv_screen_active());
    lv_image_set_src(img, &s_image);
    lv_obj_center(img);
    bsp_display_unlock();
    bsp_display_brightness_set(80);
}
