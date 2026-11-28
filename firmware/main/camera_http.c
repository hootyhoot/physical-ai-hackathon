#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#include "esp_check.h"
#include "driver/jpeg_encode.h"
#include "esp_event.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "linux/videodev2.h"
#include "mosaico_module_camera.h"
#include "nvs_flash.h"
#include "sensors.h"
#include "bsp/esp_mosaico.h"
#include <stdlib.h>
#include "esp_timer.h"

#define CAMERA_RETRY_DELAY_MS      500
#define JPEG_QUALITY               80
#define JPEG_TIMEOUT_MS            1000

static const char *TAG = "camera_http";

typedef struct {
    mosaico_camera_handle_t camera;
    jpeg_encoder_handle_t jpeg_encoder;
    uint8_t *jpeg_buffer;
    size_t jpeg_capacity;
    SemaphoreHandle_t frame_lock;
    httpd_handle_t http;
} app_context_t;

static app_context_t s_app;

static esp_err_t camera_wait_and_open(void)
{
    mosaico_camera_config_t config = MOSAICO_CAMERA_DEFAULT_CONFIG();
    config.pixel_format = V4L2_PIX_FMT_UYVY;
    while (true) {
        esp_err_t ret = mosaico_camera_new(&config, &s_app.camera);
        if (ret == ESP_OK) {
            ret = mosaico_camera_open(s_app.camera);
        }
        if (ret == ESP_OK) {
            ret = mosaico_camera_start_stream(s_app.camera);
        }
        if (ret == ESP_OK) {
            return ESP_OK;
        }
        if (s_app.camera) {
            const esp_err_t cleanup_ret = mosaico_camera_del(s_app.camera);
            if (cleanup_ret == ESP_OK) {
                s_app.camera = NULL;
            } else {
                return cleanup_ret;
            }
        }
        ESP_LOGW(TAG, "Open camera failed, retrying: %s", esp_err_to_name(ret));
        vTaskDelay(pdMS_TO_TICKS(CAMERA_RETRY_DELAY_MS));
    }
}

static esp_err_t app_buffers_init(void)
{
    s_app.frame_lock = xSemaphoreCreateMutex();
    ESP_RETURN_ON_FALSE(s_app.frame_lock, ESP_ERR_NO_MEM, TAG, "frame lock");

    mosaico_camera_info_t info = {0};
    ESP_RETURN_ON_ERROR(mosaico_camera_get_info(s_app.camera, &info), TAG, "camera info");
    const jpeg_encode_memory_alloc_cfg_t memory = {
        .buffer_direction = JPEG_ENC_ALLOC_OUTPUT_BUFFER,
    };
    s_app.jpeg_buffer = jpeg_alloc_encoder_mem(info.frame_buffer_size, &memory, &s_app.jpeg_capacity);
    ESP_RETURN_ON_FALSE(s_app.jpeg_buffer, ESP_ERR_NO_MEM, TAG, "JPEG output buffer");

    const jpeg_encode_engine_cfg_t engine_config = {
        .timeout_ms = JPEG_TIMEOUT_MS,
    };
    ESP_RETURN_ON_ERROR(jpeg_new_encoder_engine(&engine_config, &s_app.jpeg_encoder), TAG, "JPEG encoder");
    return ESP_OK;
}

static esp_err_t capture_jpeg(size_t *jpeg_size)
{
    mosaico_camera_frame_t frame = {0};
    ESP_RETURN_ON_ERROR(mosaico_camera_get_frame(s_app.camera, &frame), TAG, "get frame");

    esp_err_t err = ESP_ERR_NOT_SUPPORTED;
    uint32_t encoded_size = 0;
    if (frame.pixel_format == V4L2_PIX_FMT_UYVY && frame.size) {
        const jpeg_encode_cfg_t config = {
            .height = frame.height,
            .width = frame.width,
            .src_type = JPEG_ENCODE_IN_FORMAT_YUV422,
            .sub_sample = JPEG_DOWN_SAMPLING_YUV422,
            .image_quality = JPEG_QUALITY,
        };
        err = jpeg_encoder_process(s_app.jpeg_encoder, &config, frame.data, frame.size, s_app.jpeg_buffer,
                                   s_app.jpeg_capacity, &encoded_size);
    }
    const esp_err_t return_err = mosaico_camera_return_frame(s_app.camera, &frame);
    ESP_RETURN_ON_ERROR(err, TAG, "JPEG encode");
    ESP_RETURN_ON_ERROR(return_err, TAG, "return frame");
    *jpeg_size = encoded_size;
    return ESP_OK;
}

static esp_err_t handle_jpg(httpd_req_t *req)
{
    if (xSemaphoreTake(s_app.frame_lock, pdMS_TO_TICKS(3000)) != pdTRUE) {
        httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "busy");
        return ESP_FAIL;
    }

    size_t jpeg_size = 0;
    esp_err_t err = capture_jpeg(&jpeg_size);
    if (err != ESP_OK) {
        xSemaphoreGive(s_app.frame_lock);
        httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "capture failed");
        return ESP_FAIL;
    }

    httpd_resp_set_type(req, "image/jpeg");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    err = httpd_resp_send(req, (const char *)s_app.jpeg_buffer, jpeg_size);
    xSemaphoreGive(s_app.frame_lock);
    return err;
}

static esp_err_t handle_status(httpd_req_t *req)
{
    char body[96];
    snprintf(body, sizeof(body), "{\"ip\":\"%s\",\"uptime\":%lld}", net_ip_str(),
             (long long)(esp_timer_get_time() / 1000000));
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_send(req, body, HTTPD_RESP_USE_STRLEN);
}

static esp_err_t handle_vol(httpd_req_t *req)
{
    char query[32] = "";
    char val[8] = "";
    if (httpd_req_get_url_query_str(req, query, sizeof(query)) == ESP_OK &&
        httpd_query_key_value(query, "v", val, sizeof(val)) == ESP_OK) {
        int v = atoi(val);
        media_sys_set_volume(v < 0 ? 0 : (v > 100 ? 100 : v));
    }
    return httpd_resp_sendstr(req, "ok");
}

static esp_err_t handle_mic(httpd_req_t *req)
{
    char query[32] = "";
    char val[8] = "";
    if (httpd_req_get_url_query_str(req, query, sizeof(query)) == ESP_OK &&
        httpd_query_key_value(query, "db", val, sizeof(val)) == ESP_OK) {
        int v = atoi(val);
        media_sys_set_mic_gain((float)(v < 0 ? 0 : (v > 36 ? 36 : v)));
    }
    return httpd_resp_sendstr(req, "ok");
}

static esp_err_t handle_buzz(httpd_req_t *req)
{
    char query[32] = "";
    char val[8] = "";
    int ms = 500;
    if (httpd_req_get_url_query_str(req, query, sizeof(query)) == ESP_OK &&
        httpd_query_key_value(query, "ms", val, sizeof(val)) == ESP_OK) {
        ms = atoi(val);
    }
    if (ms < 50) {
        ms = 50;
    }
    if (ms > 3000) {
        ms = 3000;
    }
    bsp_motor_set(true);
    vTaskDelay(pdMS_TO_TICKS(ms));
    bsp_motor_set(false);
    return httpd_resp_send(req, "ok", HTTPD_RESP_USE_STRLEN);
}

esp_err_t camera_http_start(void)
{
    ESP_RETURN_ON_ERROR(bsp_motor_init(), TAG, "motor");
    ESP_RETURN_ON_ERROR(camera_wait_and_open(), TAG, "camera");
    ESP_RETURN_ON_ERROR(app_buffers_init(), TAG, "buffers");

    httpd_config_t config = HTTPD_DEFAULT_CONFIG();
    config.lru_purge_enable = true;
    config.max_open_sockets = 7;
    config.stack_size = 8192;
    ESP_RETURN_ON_ERROR(httpd_start(&s_app.http, &config), TAG, "httpd start");

    const httpd_uri_t jpg_uri = {.uri = "/jpg", .method = HTTP_GET, .handler = handle_jpg};
    const httpd_uri_t status_uri = {.uri = "/status", .method = HTTP_GET, .handler = handle_status};
    const httpd_uri_t buzz_uri = {.uri = "/buzz", .method = HTTP_POST, .handler = handle_buzz};
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_app.http, &jpg_uri), TAG, "/jpg");
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_app.http, &status_uri), TAG, "/status");
    const httpd_uri_t vol_uri = {.uri = "/vol", .method = HTTP_POST, .handler = handle_vol};
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_app.http, &buzz_uri), TAG, "/buzz");
    const httpd_uri_t mic_uri = {.uri = "/mic", .method = HTTP_POST, .handler = handle_mic};
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_app.http, &vol_uri), TAG, "/vol");
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_app.http, &mic_uri), TAG, "/mic");
    return ESP_OK;
}
