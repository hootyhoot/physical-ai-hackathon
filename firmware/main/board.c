#include "bsp/esp_mosaico.h"
#include "common.h"
#include "esp_log.h"

#define TAG "BOARD"

int init_board(void)
{
    ESP_LOGI(TAG, "ESP-Mosaico board ready (audio codecs are opened in media_sys)");
    return 0;
}
