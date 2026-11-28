# CareBuddy

Voice care assistant for an elderly person, running on the ESP-Mosaico. Mic, speaker, camera, IMU and battery
are all on the device. A Python server on the laptop does scheduling, Telegram, QR decode and the RTSP snapshot.
Speech (STT, LLM, TTS) runs on the Agora Studio agent "CareMate".

## Features

1. **Medication reminders** — the device speaks at set times (`server/config.yaml` `med_slots`).
2. **No-movement watchdog** — every 5 minutes with no device movement it asks "Are you okay?", waits 60 s, then alerts the family on Telegram with an RTSP photo and a device-camera photo.
3. **Morning check-up** — after the alarm it asks how the user feels and sends the answer to the family chat.
4. **Voice alarm** — the user sets the wake-up time by voice. If the device is not moved within 5 minutes of ringing, the family is alerted.
5. **Snapshots on demand** — one RTSP frame plus the built-in camera, taken only when an alert fires.
6. **Forgot the device** — voice nag if it sits still after the alarm, then an alert.
7. **Charge reminder** — voice reminder when the battery is low or at bedtime.
8. **QR medication confirm** — show a `MED...` QR code to the built-in camera to mark meds as taken; the user can ask by voice what they have taken.

## Layout

- `server/` — FastAPI brain. Setup and run: `server/README.md`. Secrets go in `server/.env` (copy `.env.example`).
- `fe/` — React device dashboard. Build and development instructions are in `server/README.md`.
- `firmware/` — ESP-IDF app. Wi-Fi and Agora credentials go in `firmware/sdkconfig.local` (git-ignored).
- `rebuild.sh` — incremental firmware build; `./rebuild.sh flash` also flashes and follows logs.
- `docs/IMPLEMENTATION.md` — the implementation spec.
