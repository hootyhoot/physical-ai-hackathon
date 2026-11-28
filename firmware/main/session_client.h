#pragma once

#include "esp_err.h"

typedef struct {
    char channel[128];
    char uid[65];
    char agent_uid[65];
    char conversation_id[128];
} session_t;

esp_err_t session_client_start(session_t *s);
esp_err_t session_client_stop(const session_t *s);
