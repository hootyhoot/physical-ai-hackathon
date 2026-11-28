#pragma once

#include "esp_err.h"

esp_err_t events_post(const char *json);
const char *net_ip_str(void);
void send_hello(void);
void motion_start(void);
void battery_start(void);
esp_err_t camera_http_start(void);
void media_sys_set_volume(int vol);
void media_sys_set_mic_gain(float db);
void display_image_start(void);
