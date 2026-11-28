# CareBuddy — elderly care voice assistant (ESP-Mosaico + Agora)

Hackathon build. No tests. Simplest thing that works.

## 1. Architecture (decision: thin device, Python "brain" server)

```
 ESP-Mosaico (C, ESP-IDF)                     Brain server (Python, laptop/VPS, same Wi-Fi)
 ├ Agora RTC audio (mic<->speaker) ──────┐    ├ scheduler + state machines (features 1-8)
 ├ BMI270 motion  ── POST /event ───────────▶ ├ state.json (meds taken, alarm, last movement...)
 ├ BQ27220 battery ─ POST /event ───────────▶ ├ /v1/chat/completions  <── Agora ConvoAI agent calls this (custom LLM)
 ├ HTTP :80  GET /jpg  (OV3640 JPEG) ◀───────  ├ Agora REST: join / speak / interrupt / leave
 └ HTTP :80  POST /buzz (vibration motor) ◀──  ├ Telegram Bot API (sendMessage / sendMediaGroup)
                                              ├ RTSP snapshot (ffmpeg one-shot)
                       Agora cloud ◀──────────┘ └ QR decode (OpenCV) on frames pulled from device /jpg
              (ASR + TTS + turn-taking; agent joins same RTC channel as device)
```

Why: Telegram, RTSP, scheduling, QR, state are 10x simpler in Python than C. The device only does what
needs hardware: audio, IMU, battery, camera JPEG, vibration. The LLM callback is how the server hears what
the user said and decides the reply (so "did I take my meds?" is answered from real state).

**"Movement" = the device moving (BMI270).** It is worn/carried by the person; set down = no movement.
Say so in the demo.

### Keys / accounts needed (user supplies later, all in `server/.env`)
`AGORA_APP_ID`, `AGORA_APP_CERT`, `AGORA_CUSTOMER_KEY`, `AGORA_CUSTOMER_SECRET`, `TELEGRAM_BOT_TOKEN`,
`TELEGRAM_CHAT_ID`, `RTSP_URL`, `DEVICE_URL` (e.g. http://192.168.1.50), plus **two extras Agora does not
include by default — verify in docs, ask user**: `LLM_API_KEY` (Anthropic, model `claude-haiku-4-5-20251001`)
and TTS vendor key (or Agora `credential_mode: "managed"` if the account allows it).

### Risk #1 — Agora RTC on ESP32-S31 (do this first, 30 min timebox)
Agora IoT SDK is documented for ESP32-S3; S31 support is unverified. Milestone 0 = prove device joins a
channel and audio works. **Fallback (decide at M0, no debate):** a static `server/static/client.html` using
Agora Web SDK joins the same channel from a phone/laptop as the audio endpoint; the Mosaico still does
IMU/battery/camera/buzz. Everything else is identical.

## 2. Repo layout

```
docs/PLAN.md
firmware/            ESP-IDF app "carebuddy" (create via `python mosaico.py project init carebuddy` in
                     ../esp-mosaico-vibe, then move into firmware/; or symlink projects/carebuddy -> here)
server/
  main.py            FastAPI app, routes, startup (starts scheduler task)
  config.py          env + config.yaml (times, thresholds)
  state.py           State dataclass <-> state.json
  agora.py           token build, ensure_agent(), speak(), interrupt(), leave()
  llm.py             /v1/chat/completions (SSE) -> Anthropic w/ tools; builds system prompt from state
  telegram.py        send_text, send_alert(text, photos)
  snapshot.py        capture_all() -> {rtsp, device}; rtsp via ffmpeg one-shot
  device.py          get_jpg(), buzz(ms)
  qr.py              scan(jpg_bytes) -> str|None  (cv2.QRCodeDetector)
  flows/             scheduler.py + one file per feature group (see §4)
  config.yaml  .env.example  requirements.txt
```

## 3. Contracts (so 3 agents can work in parallel)

**Device HTTP server** (on device): `GET /jpg` → one JPEG; `GET /status` → `{ip,uptime}`; `POST /buzz?ms=500`.
**Device → server** `POST {SERVER_URL}/event` JSON (SERVER_URL in Kconfig/NVS):
- `{"type":"hello","ip":"..."}` on boot
- `{"type":"motion","moving":true,"score":0.12}` every 5 s (moving = mean |accel magnitude − 1g| over the
  window > threshold, or gyro > threshold)
- `{"type":"battery","pct":63,"charging":false}` every 60 s
**Server → device** only the two calls above via `device.py`.
**RTC**: channel `carebuddy`, device uid `1`, agent uid `100`. Device gets its token from `GET /device/token`.

**Python interfaces agent 2 delivers, agent 3 consumes:**
```python
state.S                      # singleton State; S.save()
agora.ensure_agent() -> None # idempotent join (agent idle_timeout long)
agora.speak(text: str) -> None   # POST /speak priority=INTERRUPT; calls ensure_agent first
telegram.send_alert(text: str, photos: list[bytes]) -> None  # 0-2 photos as media group
snapshot.capture_all() -> list[bytes]   # [rtsp_jpg?, device_jpg?] skip failures silently
device.get_jpg() -> bytes ; device.buzz(ms:int) -> None
qr.scan(jpg: bytes) -> str | None
# llm.py exposes tool-call hook agent 3 implements:
flows.on_tool(name: str, args: dict) -> str     # returns text result fed back to the LLM
flows.set_pending(question: str|None)           # tells llm.py what we just asked, injected in system prompt
```
LLM tools (defined in llm.py, handled by `flows.on_tool`): `confirm_ok()`, `set_alarm(time_hhmm)`,
`record_checkup(summary, has_pain: bool)`. Medication status is NOT a tool: `llm.py` injects
`S.meds_today` + current time into the system prompt so the model answers "did I take my meds?" directly.
System prompt: warm, 1–2 short sentences, speak slowly, elderly user, never give medical advice.

**State fields** (`state.py`): `last_motion_ts, last_ok_ts, moving, battery_pct, charging, alarm_time,
alarm_state, checkup_state, meds_today{slot: taken_ts|None}, last_alert_ts, last_charge_prompt_ts, device_ip`.

## 4. Flows (server/flows/, single asyncio tick loop every 1 s; each flow = `async def tick(now)`)

Config defaults (`config.yaml`): `awake_start 08:00`, `awake_end 21:00` (quiet hours = no watchdog),
`check_interval_min 5`, `ok_wait_s 60`, `alert_cooldown_min 30`, `med_slots [08:00, 13:00, 20:00]`,
`med_nag_min 5`, `med_window_min 30`, `low_battery_pct 20`, `bedtime 21:00`.

**F2 watchdog** (`watchdog.py`) — active only inside awake window AND `checkup_state != pending-wakeup`.
Every 5 min: if `moving` in last 5 min → nothing. Else `speak("Are you okay?")`, `set_pending`, wait 60 s
for `confirm_ok` tool call OR movement. No response → `send_alert("No movement for {N} minutes detected,
please check in by calling your parent. Last check-in: {last_ok}. Battery {pct}%.", capture_all())`.
After an alert, suppress further alerts for `alert_cooldown_min`.
**F1 meds reminder + F8 QR** (`meds.py`) — at each slot time: `speak("It's time for your medication")`,
state `meds_pending[slot]`. While pending (max 30 min): every 2 s `qr.scan(device.get_jpg())`; any QR whose
payload starts with `MED` ⇒ mark `meds_today[slot]=now`, `speak("Thank you, I've noted your medication")`,
telegram text "✅ {slot} medication taken at HH:MM". Re-nag every 5 min. Window expires ⇒ telegram
"⚠️ {slot} medication not confirmed". `meds_today` resets at midnight. Question answering is via LLM prompt.
**F4 alarm** (`alarm.py`) — evening/at bedtime or on user ask: LLM tool `set_alarm("06:30")`. Also at
`bedtime` if no alarm set: `speak("What time would you like to wake up?")`. At alarm time: `alarm_state=ringing`,
`device.buzz` + `speak("Good morning! Time to wake up")` every 30 s until motion. No motion within 5 min of
alarm ⇒ alert group ("Alarm rang 5 min ago, no movement") with snapshots. On motion ⇒ `checkup_state=due`.
**F3 daily check-up** (`checkup.py`) — when `checkup_state==due`: `speak("How are you feeling this morning?
Any pains or aches?")`; LLM converses; tool `record_checkup(summary, has_pain)` ⇒ telegram
"🌅 Morning check-up: {summary}" (+ ⚠️ if pain). State ⇒ `carry_check`.
**F6 forgot to bring device** (`carry.py`) — in `carry_check` (after alarm pickup and after check-up): if device
not moving for 60 s ⇒ `speak("Don't forget to bring me!")` (repeat each 60 s); stationary 5 min ⇒ alert
"Device left behind after morning routine" + snapshots. Any sustained motion ⇒ clear, watchdog active.
**F7 charge reminder** (`charge.py`) — `battery_pct < 20 and not charging` ⇒ `speak("My battery is low,
please put me on the charger")`, at most every 30 min; also at `bedtime` if pct<50 and not charging.
**F5 snapshots** — only inside `snapshot.capture_all()`: ffmpeg `-rtsp_transport tcp -i $RTSP_URL -frames:v 1 -f image2 -`
(timeout 8 s) + `device.get_jpg()`; no background polling, called only when an alert fires.

Proactive speech always: `flows.set_pending(q)` then `agora.speak(text)`. All alerts go through one helper
`alert(text)` in `flows/__init__.py` that applies cooldown + snapshots + telegram.

## 5. Firmware scope (C, firmware/)

Components under `components/app_*` per SDK rules (`app_wifi`, `app_motion`, `app_battery`, `app_http`,
`app_agora`, `main` only wires). Reference examples (in `../esp-mosaico-vibe/submodule/esp-mosaico-bsp/examples`):
`imu_gesture` (BMI270), `wifi_http_cam` (OV3640 JPEG + HTTP /jpg — copy the handler), `audio_loopback` /
`voice_wake_cmd` (ES8311 I2S mic+speaker), `device_settings`/`low_power_wakeup` (battery/BQ27220). Wi-Fi STA creds +
SERVER_URL + Agora appid via Kconfig `menuconfig`. Camera is on the left slot; **console is UART** (GPIO33 shared
with camera D2). Build: `idf.py --preview set-target esp32s31`, ESP-IDF pinned SHA in SDK `AGENTS.md`.
Device ops ONLY via `python mosaico.py` (never `idf.py flash`) — see SDK `AGENTS.md`.

## 6. Milestones (push after each)

| M | What | Owner |
|---|------|-------|
| M0 | Scaffold repo, `.env.example`, **Agora RTC-on-device spike or web-client fallback decision** | A + B |
| M1 | Server infra: config/state/telegram/snapshot/agora/llm/main; `/event` accepts fake JSON; Telegram text+photo sent from a curl | B |
| M1 | Firmware: Wi-Fi, `/jpg`, motion+battery POSTs, buzz | A |
| M2 | Flows F2, F1+F8, F7 | C |
| M3 | Flows F4, F3, F6 + hardening, README with demo script (curl commands to fake events) | C |
| M4 | Integration on real device, tweak thresholds | all |

## 7. Out of scope
Tests, auth, multi-user, DB, OTA, wake word, UI on the 480×480 screen (optional: show clock/status text only),
night-time monitoring, Docker.
