# CareBuddy

**Track: Social Impact**

A voice care companion for elderly people living at home, running on the ESP-Mosaico. It reminds them to take
their medication, checks on them when the device has not moved, and tells their family on Telegram when something
looks wrong. Mic, speaker, camera, IMU and battery gauge are all on the device. A Python server on the laptop does
scheduling, Telegram, QR decode and the RTSP snapshot. Speech (STT, LLM, TTS) runs on an Agora Conversational AI agent.

## Problem

Older adults who live alone are easy to lose track of: missed medication, a fall, or a quiet morning can go unnoticed
for hours. CareBuddy gives them a friendly voice they can talk to and gives their family a way to be told early.

## Architecture

```
                        ┌──────────────────────────────┐
                        │ Agora Conversational AI      │
                        │ (CareMate: STT + LLM + TTS)  │
                        └──────▲───────────────▲───────┘
         WebRTC audio (WHIP)    │               │  REST: join / speak / update / history / leave
 ┌───────────────────────┐      │               │      ┌──────────────────────────────────────┐
 │ ESP-Mosaico (device)  │──────┘               └──────│ Brain server (FastAPI, laptop)       │
 │ mic + speaker (ES8311)│                             │ scheduler thread, 1 s tick           │
 │ camera, IMU, battery  │── POST /event, /session ───▶│ flows: watchdog, meds, morning,      │
 │ display (image)       │◀── GET /jpg, POST /buzz,    │        charge                        │
 │ HTTP: /jpg /buzz      │        /vol, /mic ──────────│ state.json (survives restarts)       │
 │       /vol /mic       │                             │ dashboard (React) at /               │
 └───────────────────────┘                             └───────┬───────────────┬──────────────┘
                                                               │               │
                                                       Telegram Bot API   ffmpeg → RTSP camera
```

**Device (ESP-IDF)**
- **Boot:** it marks itself healthy to Iris and draws the image. It then starts the codecs, joins Wi-Fi, and asks the server `POST /session/start`.
- **Voice:** the server returns the channel, uid and agent uid. The device signs its own Agora token with the App Certificate and joins by WHIP, with Opus at 16 kHz mono.
- **Sensors:** the IMU is read every 100 ms and a motion event is posted every 5 s. The battery gauge is posted every minute.
- **Local HTTP:** `/jpg` (camera snapshot), `/buzz`, `/vol` and `/mic`.

**Server (Python)**
- **Session:** `agora.py` joins the Agora agent with our prompt, then makes it speak, updates its context, and reads back what the user said.
- **Flows:** one scheduler thread runs four flows:
  - **Watchdog:** no motion, then "Are you okay?", then an alert after the wait.
  - **Meds:** reminders, then QR scan polling every 2 s.
  - **Morning:** alarm, check-up and forgotten-device nag.
  - **Charge:** low-battery and bedtime reminders.
- **Alerts:** one `alert()` helper sends the Telegram message with an RTSP frame and a device-camera frame.
- **Input:** what the user said comes from Agora's conversation history. There are no LLM tool calls, only keyword and time parsing, and an echo filter drops the agent's own words.

**Agora:** one Studio agent does all speech work. Its prompt, greeting and turn-taking are overridden at every join.

## Features

1. **Medication reminders** — the device speaks at set times (`server/config.yaml` `med_slots`).
2. **No-movement watchdog** — every 5 minutes with no device movement it asks "Are you okay?", waits 60 s, then alerts the family on Telegram with an RTSP photo and a device-camera photo.
3. **Morning check-up** — after the alarm it asks how the user feels and sends the answer to the family chat.
4. **Voice alarm** — the user sets the wake-up time by voice. If the device is not moved within 5 minutes of ringing, the family is alerted.
5. **Snapshots on demand** — one RTSP frame plus the built-in camera, taken only when an alert fires.
6. **Forgot the device** — voice nag if it sits still after the alarm, then an alert.
7. **Charge reminder** — voice reminder when the battery is low or at bedtime.
8. **QR medication confirm** — show a `MED...` QR code to the built-in camera to mark meds as taken; the user can ask by voice what they have taken.

## Tech stack

- **Hardware:** ESP-Mosaico (ESP32-S31), ES8311 codec, camera board, BMI270 IMU, BQ27220 battery gauge, CO5300 display.
- **Firmware:** ESP-IDF, Espressif WebRTC solution (Agora WHIP), Mosaico BSP and ESP-Iris.
- **Voice:** Agora Conversational AI (speech-to-text, LLM and text-to-speech on Agora).
- **Server:** Python, FastAPI, OpenCV (QR decode), ffmpeg (RTSP snapshot), Telegram Bot API.
- **Dashboard:** React and Vite, served by the server at `/`.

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
