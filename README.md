# CareBuddy

**Track: Social Impact**

A voice care companion for elderly people living at home, running on the ESP-Mosaico. It reminds them to take
their medication, checks on them when the device has not moved, and tells their family on Telegram when something
looks wrong. Mic, speaker, camera, IMU and battery gauge are all on the device. A Python server on the laptop does
scheduling, Telegram, QR decode and the RTSP snapshot. Speech (STT, LLM, TTS) runs on an Agora Conversational AI agent.

## Problem

Older adults who live alone are easy to lose track of: missed medication, a fall, or a quiet morning can go unnoticed
for hours. CareBuddy gives them a friendly voice they can talk to and gives their family a way to be told early.

## How it works

```
Mosaico (mic, speaker, camera, IMU, battery)
   |  WebRTC audio (Agora)            |  HTTP events and snapshots
   v                                  v
Agora Conversational AI agent    Brain server (FastAPI, laptop)
   (STT + LLM + TTS)  <-- REST --   scheduling, flows, QR decode, Telegram, RTSP snapshot
```

- The device boots, asks the server to start a voice session, and joins an Agora channel over WebRTC (WHIP, Opus).
- The server joins the Agora agent to the same channel with a CareBuddy prompt, and uses the Agora REST API to make it speak, update its context and read what the user said.
- The device reports motion and battery to the server. The server runs the care flows and sends Telegram alerts with photos.

## Tech stack

- **Hardware:** ESP-Mosaico (ESP32-S31), ES8311 codec, camera board, BMI270 IMU, BQ27220 battery gauge, CO5300 display.
- **Firmware:** ESP-IDF, Espressif WebRTC solution (Agora WHIP), Mosaico BSP and ESP-Iris.
- **Voice:** Agora Conversational AI (speech-to-text, LLM and text-to-speech on Agora).
- **Server:** Python, FastAPI, OpenCV (QR decode), ffmpeg (RTSP snapshot), Telegram Bot API.
- **Dashboard:** React and Vite, served by the server at `/`.

## Features

1. **Medication reminders** — the device speaks at set times (`server/config.yaml` `med_slots`).
2. **No-movement watchdog** — every 5 minutes with no device movement it asks "Are you okay?", waits 60 s, then alerts the family on Telegram with an RTSP photo and a device-camera photo.
3. **Morning check-up** — after the alarm it asks how the user feels and sends the answer to the family chat.
4. **Voice alarm** — the user sets the wake-up time by voice. If the device is not moved within 5 minutes of ringing, the family is alerted.
5. **Snapshots on demand** — one RTSP frame plus the built-in camera, taken only when an alert fires.
6. **Forgot the device** — voice nag if it sits still after the alarm, then an alert.
7. **Charge reminder** — voice reminder when the battery is low or at bedtime.
8. **QR medication confirm** — show a `MED...` QR code to the built-in camera to mark meds as taken; the user can ask by voice what they have taken.

## Run it

1. Server: `cd server && python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`, copy `.env.example` to `.env` and fill it, then `uvicorn main:app --host 0.0.0.0 --port 8000`. Details in `server/README.md`.
2. Dashboard: `cd fe && npm ci && npm run build`, then open `http://localhost:8000/`.
3. Firmware: put Wi-Fi and Agora credentials in `firmware/sdkconfig.local`, then `./rebuild.sh`. Flash the app with `python mosaico.py iris system-update --project firmware` from the `esp-mosaico-vibe` checkout.

## Layout

- `server/` — FastAPI brain. Setup and run: `server/README.md`. Secrets go in `server/.env` (copy `.env.example`).
- `fe/` — React device dashboard. Build and development instructions are in `server/README.md`.
- `firmware/` — ESP-IDF app. Wi-Fi and Agora credentials go in `firmware/sdkconfig.local` (git-ignored).
- `rebuild.sh` — incremental firmware build; `./rebuild.sh flash` also flashes and follows logs.
- `docs/IMPLEMENTATION.md` — the implementation spec.
