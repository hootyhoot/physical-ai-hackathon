#include "media_sys.h"
#include "sensors.h"

#include <stdint.h>
#include <string.h>

#include "av_render.h"
#include "av_render_default.h"
#include "bsp/esp_mosaico.h"
#include "esp_audio_dec_default.h"
#include "esp_audio_enc_default.h"
#include "esp_capture_defaults.h"
#include "esp_codec_dev.h"
#include "esp_log.h"
#include "settings.h"

#define TAG "MOSAICO_MEDIA"
#define AUDIO_RENDER_FIFO_SIZE (16 * 1024)
#define AUDIO_PLAYOUT_THRESHOLD_MS 100
#define MIC_GAIN_DB 12.0f
#define SPEAKER_VOLUME 60

static esp_capture_handle_t capture;
static esp_capture_audio_src_if_t *audio_source;
static av_render_handle_t player;

static esp_codec_dev_handle_t s_play;
static esp_codec_dev_handle_t s_rec;

void media_sys_set_mic_gain(float db)
{
    if (s_rec) {
        esp_codec_dev_set_in_gain(s_rec, db);
    }
}

void media_sys_set_volume(int vol)
{
    if (s_play) {
        esp_codec_dev_set_out_vol(s_play, vol);
    }
}

int media_sys_buildup(void)
{
    esp_audio_enc_register_default();
    esp_audio_dec_register_default();

    esp_codec_dev_handle_t record_handle = bsp_audio_codec_microphone_init();
    esp_codec_dev_handle_t playback_handle = bsp_audio_codec_speaker_init();
    if (record_handle == NULL || playback_handle == NULL) {
        ESP_LOGE(TAG, "Failed to initialize ES8311 codec devices");
        return -1;
    }
    s_play = playback_handle;
    s_rec = record_handle;
    esp_codec_dev_set_in_gain(record_handle, MIC_GAIN_DB);
    esp_codec_dev_set_out_vol(playback_handle, SPEAKER_VOLUME);

    esp_capture_audio_dev_src_cfg_t src_cfg = {
        .record_handle = record_handle,
    };
    audio_source = esp_capture_new_audio_dev_src(&src_cfg);
    if (audio_source == NULL) {
        ESP_LOGE(TAG, "Failed to create the audio capture source");
        return -1;
    }

    esp_capture_cfg_t capture_cfg = {
        .sync_mode = ESP_CAPTURE_SYNC_MODE_NONE,
        .audio_src = audio_source,
        .video_src = NULL,
    };
    if (esp_capture_open(&capture_cfg, &capture) != ESP_CAPTURE_ERR_OK ||
        capture == NULL) {
        ESP_LOGE(TAG, "Failed to open audio capture");
        return -1;
    }

    i2s_render_cfg_t render_cfg = {
        .play_handle = playback_handle,
    };
    audio_render_handle_t audio_render =
        av_render_alloc_i2s_render(&render_cfg);
    if (audio_render == NULL) {
        ESP_LOGE(TAG, "Failed to create the I2S audio renderer");
        return -1;
    }

    av_render_cfg_t player_cfg = {
        .audio_render = audio_render,
        .video_render = NULL,
        .audio_raw_fifo_size = 4 * 1024,
        .audio_render_fifo_size = AUDIO_RENDER_FIFO_SIZE,
        .allow_drop_data = false,
    };
    player = av_render_open(&player_cfg);
    if (player == NULL) {
        ESP_LOGE(TAG, "Failed to open the audio player");
        return -1;
    }

    av_render_audio_frame_info_t playback_info = {
        .sample_rate = AGORA_DEMO_AUDIO_SAMPLE_RATE,
        .channel = 2,
        .bits_per_sample = 16,
    };
    av_render_set_fixed_frame_info(player, &playback_info);

    uint32_t threshold = AUDIO_PLAYOUT_THRESHOLD_MS *
                         playback_info.sample_rate * playback_info.channel *
                         (playback_info.bits_per_sample / 8) / 1000;
    if (av_render_set_audio_threshold(player, threshold) != 0) {
        ESP_LOGE(TAG, "Failed to set the audio playout threshold");
        return -1;
    }

    ESP_LOGI(TAG, "Media ready: %d Hz, no AEC, %d ms playout threshold",
             AGORA_DEMO_AUDIO_SAMPLE_RATE, AUDIO_PLAYOUT_THRESHOLD_MS);
    return 0;
}

int media_sys_get_provider(esp_webrtc_media_provider_t *provider)
{
    if (provider == NULL || capture == NULL || player == NULL) {
        return -1;
    }
    provider->capture = capture;
    provider->player = player;
    return 0;
}

void media_sys_query(void)
{
    if (player != NULL) {
        av_render_query(player);
    }
}

int test_capture_to_player(void)
{
    return -1;
}

int play_music(const uint8_t *data, int size, int duration)
{
    (void)data;
    (void)size;
    (void)duration;
    return -1;
}

int stop_music(void)
{
    return -1;
}
