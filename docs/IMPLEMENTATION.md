# CareBuddy — mechanical implementation plan (v2: all audio on the Mosaico)

Supersedes `docs/PLAN.md` and the first version of this file. **Every decision is already made here. If something
is not covered: do NOT guess, do NOT add features. Stop and write the question in your final message.**

## 0. Rules for ALL agents (read first, obey literally)

1. NO TESTS. Do not create test files, test dirs, pytest config, mocks, or fixtures. Implementation only.
2. Only create/edit files in YOUR ownership list. Never touch another agent's files. If a file you need from
   another agent is missing, code against the contracts in this document and move on.
3. Copy code blocks given in this document **verbatim**. Do not "improve", rename, reformat, add logging,
   add type hints, add docstrings, or add error handling that is not shown.
4. Do not add dependencies beyond `server/requirements.txt` (Python) or the ones named for firmware.
5. Git: work on `main`. At each checkpoint named "PUSH" in your section run exactly:
   ```
   git add <only your own paths>
   git commit -m "<message given in your section>"      # no Co-Authored-By, no "Generated with", no AI mention
   git pull --rebase origin main
   git fetch origin && git diff origin/main --stat && git diff origin/main      # READ the diff; it must contain only your own paths
   git push origin main
   ```
   If the diff shows files outside your ownership, stop and report. If `git pull --rebase` conflicts, stop and report.
   Pushes are progress checkpoints (the user asked for this); they are not claims that the hardware works.
6. Python: 3.10+, **fully synchronous** code (no `async def`). Flat modules inside `server/`, imported by bare
   name (`import agora`, `from state import S`). Server runs from `server/`: `uvicorn main:app --host 0.0.0.0 --port 8000`.
7. Secrets only from env via `config.E`. Never print or commit secrets. Never invent keys.
8. Nobody builds firmware except the LEAD (see §7). Firmware agents write files only.
9. Final message: list files created, commit hashes pushed, and anything you could not do. No essays.

## 1. Fixed decisions (do not revisit)

| Topic | Decision |
|---|---|
| Hardware roles | **Everything is on the Mosaico**: mic + speaker (ES8311), camera (OV3640), IMU, battery gauge, vibration motor. The laptop/server only runs logic, Telegram, QR decode, RTSP snapshot. No browser audio page. |
| Device voice stack | Fork of Espressif `esp-webrtc-solution/solutions/agora_demo` (duplex **WHIP** to Agora, Opus 16 kHz mono; **no proprietary Agora SDK**). Cloned as sibling dir `../esp-webrtc-solution` at commit `dc3ab928137916d7b214a9a8ffe52e0e81794471`. Files copied from it are listed per-file in §5. We delete the Bot Station pairing and replace it with our own `POST /session/start`. |
| Audio hardware glue | Espressif board-manager is NOT used. `media_sys.c` takes codec handles from the Mosaico BSP: `bsp_audio_codec_microphone_init()` / `bsp_audio_codec_speaker_init()`. Capture = `esp_capture_new_audio_dev_src` (**no local AEC**, mono ES8311 has no echo reference). Echo/feedback tuning is a hardware-day item for the user. |
| Agora agent | Started by OUR server via REST `join` for every device session. Uses the Studio agent through `pipeline_id` (env `AGORA_PIPELINE_ID`, from the Studio "Embed" snippet of the agent named **CareMate**) so ASR + TTS come from the pipeline. We override `llm` to point at our server so replies use live state. If `AGORA_PIPELINE_ID` is empty the join body falls back to explicit `asr: ares` + `tts: microsoft` (Azure keys). Studio's own system prompt / greeting / failure message are not used. |
| Agora REST | Base `https://api.agora.io/api/conversational-ai-agent/v2/projects/{APP_ID}`; Basic auth (`AGORA_CUSTOMER_KEY`, `AGORA_CUSTOMER_SECRET`); `POST /join`; `POST /agents/{agent_id}/speak`; `POST /agents/{agent_id}/leave`. String UIDs: `properties.enable_string_uid = true`. |
| UIDs / channel | Device WHIP string uid `mosaico-1`; agent string uid `caremate-agent`; channel generated per session by the server: `carebuddy-<8 hex>`. |
| Session flow | Device (firmware) → `POST {SERVER}/session/start` → server `leave()`s any old agent, creates a new channel, joins the agent, returns `{app_id, channel, uid, agent_uid, conversation_id}` → device builds its own WHIP JWT with the App Certificate (code copied from demo) and joins. Device restarts the session itself whenever WebRTC drops. |
| Public URL | Agora cloud must reach our server for the LLM callback. User runs `cloudflared tunnel --url http://localhost:8000` and puts the printed `https://….trycloudflare.com` in `.env` as `PUBLIC_URL`. |
| LLM | Anthropic API, model `claude-haiku-4-5-20251001`, non-streaming call, result sent to Agora as one SSE chunk. |
| Movement | = BMI270 says the device moved. `moving` per 5 s window: mean abs change of accel magnitude between 100 ms samples > 0.015 g. |
| Charging | `charging = battery current_ma > 5` (BQ27220: positive = charging). Firmware logs current each minute so the user can flip it if reversed. |
| Server threading | One daemon thread runs the 1-second scheduler. FastAPI routes are plain `def`. All I/O is blocking `httpx`. |
| Time | Server local time, `HH:MM` strings, `datetime.datetime.now()`. |
| Firmware layout | One `main` component, flat `.c` files, no UI, no display. Device Wi-Fi via the demo's `common` component (`network_init`). Wi-Fi credentials + App ID + App Cert + server URL via `menuconfig`. |
| Alerts | One helper `flows.alert()`. Photos = RTSP frame (if `RTSP_URL` set and ffmpeg works) then device camera frame (if device reachable). |
| First-alert wording | `No movement for {mins} minutes detected, please check in by calling your parent.` (+ last check-in + battery lines). `mins` = real minutes since last device movement. |
| Agents | 3 agents: **S** (all of `server/`), **V** (firmware voice/WebRTC), **H** (firmware sensors/camera HTTP). |

## 2. LEAD STEP 0 (done by the lead BEFORE the agents start; agents never edit these files)

Do all of the following, then commit "Add server skeleton and firmware sensor header", push.

1. Clone the Espressif sibling repo (pinned):
   ```
   git clone https://github.com/espressif/esp-webrtc-solution.git ../esp-webrtc-solution
   git -C ../esp-webrtc-solution checkout dc3ab928137916d7b214a9a8ffe52e0e81794471
   ```
2. Create the files below (verbatim). The directories `server/flows/` and `firmware/main/` are created by the files.

### `.gitignore` — append
```
server/.env
server/state.json
__pycache__/
.venv/
firmware/build/
firmware/sdkconfig
firmware/sdkconfig.old
firmware/managed_components/
```

### `server/requirements.txt`
```
fastapi==0.115.*
uvicorn==0.32.*
httpx==0.27.*
anthropic>=0.40
agora-token-builder==1.0.0
opencv-python-headless>=4.9
numpy
python-dotenv
pyyaml
```

### `server/.env.example`
```
AGORA_APP_ID=
AGORA_APP_CERT=
AGORA_CUSTOMER_KEY=
AGORA_CUSTOMER_SECRET=
AGORA_PIPELINE_ID=
AZURE_TTS_KEY=
AZURE_TTS_REGION=
LLM_API_KEY=
LLM_CALLBACK_SECRET=change-me
PUBLIC_URL=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
RTSP_URL=
DEVICE_URL=http://192.168.1.50
```

### `server/config.yaml`
```yaml
awake_start: "08:00"
awake_end: "21:00"
bedtime: "21:00"
charge_bedtime_check: "21:02"
check_interval_s: 300
ok_wait_s: 60
alert_cooldown_s: 1800
med_slots: ["08:00", "13:00", "20:00"]
med_nag_s: 300
med_window_s: 1800
qr_prefix: "MED"
qr_scan_interval_s: 2
low_battery_pct: 20
bedtime_battery_pct: 50
charge_prompt_interval_s: 1800
alarm_ring_interval_s: 30
alarm_no_motion_alert_s: 300
alarm_max_ring_s: 1800
checkup_timeout_s: 300
carry_nag_s: 60
carry_alert_s: 300
device_uid: "mosaico-1"
agent_uid: "caremate-agent"
agent_idle_timeout_s: 1800
asr_language: "en-US"
tts_voice: "en-US-JennyNeural"
llm_model: "claude-haiku-4-5-20251001"
```

### `server/config.py`
```python
import os
from types import SimpleNamespace
import yaml
from dotenv import load_dotenv

_here = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(_here, ".env"))

with open(os.path.join(_here, "config.yaml")) as _f:
    C = SimpleNamespace(**yaml.safe_load(_f))

_keys = [
    "AGORA_APP_ID", "AGORA_APP_CERT", "AGORA_CUSTOMER_KEY", "AGORA_CUSTOMER_SECRET", "AGORA_PIPELINE_ID",
    "AZURE_TTS_KEY", "AZURE_TTS_REGION", "LLM_API_KEY", "LLM_CALLBACK_SECRET",
    "PUBLIC_URL", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "RTSP_URL", "DEVICE_URL",
]
E = SimpleNamespace(**{k: os.environ.get(k, "") for k in _keys})
```

### `server/state.py`
```python
import json
import os
import time
from dataclasses import dataclass, field, asdict

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")


@dataclass
class State:
    last_motion_ts: float = 0.0
    moving: bool = False
    battery_pct: int = 100
    charging: bool = False
    device_ip: str = ""
    last_ok_ts: float = 0.0
    last_alert_ts: float = 0.0
    last_charge_prompt_ts: float = 0.0
    charge_bedtime_date: str = ""
    pending_question: str = ""
    pending_since: float = 0.0
    watch_state: str = "idle"          # idle | asking
    watch_last_check_ts: float = 0.0
    watch_ask_ts: float = 0.0
    meds_date: str = ""
    meds_taken: dict = field(default_factory=dict)    # "08:00" -> "08:03"
    meds_started: list = field(default_factory=list)  # slots already started today
    meds_pending: str = ""
    meds_pending_since: float = 0.0
    meds_last_nag_ts: float = 0.0
    meds_last_scan_ts: float = 0.0
    alarm_time: str = ""
    alarm_fired_date: str = ""
    bedtime_date: str = ""
    morning: str = "idle"              # idle | ringing | checkup | carry
    morning_since: float = 0.0
    morning_last_ring_ts: float = 0.0
    morning_last_nag_ts: float = 0.0
    morning_alerted: bool = False
    agent_id: str = ""
    channel: str = ""

    def save(self):
        tmp = _PATH + ".tmp"
        with open(tmp, "w") as f:
            json.dump(asdict(self), f)
        os.replace(tmp, _PATH)


def _load():
    s = State()
    if os.path.exists(_PATH):
        try:
            with open(_PATH) as f:
                data = json.load(f)
            for k, v in data.items():
                if hasattr(s, k):
                    setattr(s, k, v)
        except Exception:
            pass
    now = time.time()
    s.last_motion_ts = now
    s.watch_state = "idle"
    s.watch_last_check_ts = now
    s.meds_last_scan_ts = 0.0
    s.agent_id = ""
    s.channel = ""
    return s


S = _load()
```

### `server/flows/__init__.py`
```python
import datetime
import time

import snapshot
import telegram
from config import C
from state import S


def set_pending(question):
    S.pending_question = question
    S.pending_since = time.time() if question else 0.0


def alert(text, photos=True, cooldown=False):
    now = time.time()
    if cooldown and now - S.last_alert_ts < C.alert_cooldown_s:
        return False
    imgs = snapshot.capture_all() if photos else []
    telegram.send_alert(text, imgs)
    S.last_alert_ts = now
    return True


def on_tool(name, args):
    now = time.time()
    if name == "confirm_ok":
        S.last_ok_ts = now
        set_pending("")
        return "Recorded that the user is okay."
    if name == "set_alarm":
        t = str(args.get("time_hhmm", "")).strip()
        try:
            parsed = datetime.datetime.strptime(t, "%H:%M")
        except ValueError:
            return "Invalid time. Ask the user again for a time like 06:30."
        S.alarm_time = parsed.strftime("%H:%M")
        S.alarm_fired_date = ""
        set_pending("")
        return "Alarm set for " + S.alarm_time + "."
    if name == "record_checkup":
        summary = str(args.get("summary", "")).strip() or "No details given."
        pain = bool(args.get("has_pain", False))
        prefix = "⚠️" if pain else "\U0001f305"
        alert(prefix + " Morning check-up: " + summary, photos=False)
        if S.morning == "checkup":
            S.morning = "carry"
            S.morning_since = now
            S.morning_last_nag_ts = now
        set_pending("")
        return "Check-up recorded. Say a short kind goodbye and remind the user to bring the device with them."
    return "Unknown tool."
```


### `firmware/main/sensors.h`
```c
#pragma once

#include "esp_err.h"

esp_err_t events_post(const char *json);
const char *net_ip_str(void);
void send_hello(void);
void motion_start(void);
void battery_start(void);
esp_err_t camera_http_start(void);
```

## 3. AGENT S — "server" (part 1: integrations, LLM callback, API)

**Agent S owns all of `server/` except the lead's step-0 files.** Part 1 files: `server/agora.py`, `server/llm.py`,
`server/telegram.py`, `server/snapshot.py`, `server/device.py`, `server/qr.py`, `server/main.py`.
Part 2 (§4) files: `server/flows/{scheduler,watchdog,meds,morning,charge}.py`, `server/README.md`.
**Needs:** Lead step 0 already pushed (`git pull --rebase origin main` first). Do NOT edit `server/flows/__init__.py`,
`state.py`, `config.py`, `config.yaml`, `.env.example`, `requirements.txt`.

Create each file with exactly the content below.

### `server/device.py`
```python
import httpx

from config import E
from state import S


def _base():
    if S.device_ip:
        return "http://" + S.device_ip
    return E.DEVICE_URL.rstrip("/")


def get_jpg():
    r = httpx.get(_base() + "/jpg", timeout=5)
    r.raise_for_status()
    return r.content


def buzz(ms):
    try:
        httpx.post(_base() + "/buzz?ms=" + str(int(ms)), timeout=3)
    except Exception as e:
        print("buzz failed:", e)
```

### `server/qr.py`
```python
import cv2
import numpy as np

_det = cv2.QRCodeDetector()


def scan(jpg):
    img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return None
    data, _, _ = _det.detectAndDecode(img)
    return data or None
```

### `server/snapshot.py`
```python
import subprocess

import device
from config import E


def _rtsp():
    if not E.RTSP_URL:
        return None
    try:
        p = subprocess.run(
            ["ffmpeg", "-y", "-rtsp_transport", "tcp", "-i", E.RTSP_URL,
             "-frames:v", "1", "-q:v", "3", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
            capture_output=True, timeout=10)
        if p.returncode == 0 and p.stdout:
            return p.stdout
    except Exception as e:
        print("rtsp snapshot failed:", e)
    return None


def capture_all():
    out = []
    a = _rtsp()
    if a:
        out.append(a)
    try:
        out.append(device.get_jpg())
    except Exception as e:
        print("device snapshot failed:", e)
    return out
```

### `server/telegram.py`
```python
import json

import httpx

from config import E


def send_alert(text, photos):
    base = "https://api.telegram.org/bot" + E.TELEGRAM_BOT_TOKEN
    try:
        if len(photos) == 0:
            r = httpx.post(base + "/sendMessage",
                           data={"chat_id": E.TELEGRAM_CHAT_ID, "text": text}, timeout=20)
        elif len(photos) == 1:
            r = httpx.post(base + "/sendPhoto",
                           data={"chat_id": E.TELEGRAM_CHAT_ID, "caption": text[:1024]},
                           files={"photo": ("snap.jpg", photos[0], "image/jpeg")}, timeout=30)
        else:
            media = []
            files = {}
            for i, b in enumerate(photos[:2]):
                item = {"type": "photo", "media": "attach://p" + str(i)}
                if i == 0:
                    item["caption"] = text[:1024]
                media.append(item)
                files["p" + str(i)] = ("p" + str(i) + ".jpg", b, "image/jpeg")
            r = httpx.post(base + "/sendMediaGroup",
                           data={"chat_id": E.TELEGRAM_CHAT_ID, "media": json.dumps(media)},
                           files=files, timeout=30)
        if r.status_code != 200:
            print("telegram error:", r.status_code, r.text)
    except Exception as e:
        print("telegram failed:", e)
```

### `server/agora.py`
```python
import time
import uuid

import httpx
from agora_token_builder import RtcTokenBuilder

from config import C, E
from state import S

_BASE = "https://api.agora.io/api/conversational-ai-agent/v2/projects/" + E.AGORA_APP_ID
_AUTH = (E.AGORA_CUSTOMER_KEY, E.AGORA_CUSTOMER_SECRET)


def _agent_token(channel):
    expire = int(time.time()) + 86400
    return RtcTokenBuilder.buildTokenWithAccount(
        E.AGORA_APP_ID, E.AGORA_APP_CERT, channel, C.agent_uid, 1, expire)


def leave():
    if not S.agent_id:
        return
    try:
        httpx.post(_BASE + "/agents/" + S.agent_id + "/leave", auth=_AUTH, timeout=15)
    except Exception as e:
        print("agora leave failed:", e)
    S.agent_id = ""
    S.channel = ""


def start():
    leave()
    channel = "carebuddy-" + uuid.uuid4().hex[:8]
    props = {
        "channel": channel,
        "token": _agent_token(channel),
        "agent_rtc_uid": C.agent_uid,
        "remote_rtc_uids": [C.device_uid],
        "enable_string_uid": True,
        "idle_timeout": C.agent_idle_timeout_s,
        "llm": {
            "url": E.PUBLIC_URL.rstrip("/") + "/v1/chat/completions",
            "api_key": E.LLM_CALLBACK_SECRET,
            "style": "openai",
            "system_messages": [{"role": "system", "content": "You are CareBuddy."}],
            "input_modalities": ["text"],
            "params": {"model": C.llm_model},
        },
    }
    body = {"name": "carebuddy-" + uuid.uuid4().hex[:8], "properties": props}
    if E.AGORA_PIPELINE_ID:
        body["pipeline_id"] = E.AGORA_PIPELINE_ID
    else:
        props["asr"] = {"vendor": "ares", "language": C.asr_language}
        props["tts"] = {
            "vendor": "microsoft",
            "params": {"key": E.AZURE_TTS_KEY, "region": E.AZURE_TTS_REGION,
                       "voice_name": C.tts_voice},
        }
    r = httpx.post(_BASE + "/join", json=body, auth=_AUTH, timeout=20)
    if r.status_code != 200:
        print("agora join failed:", r.status_code, r.text)
        raise RuntimeError("agora join failed")
    S.agent_id = r.json()["agent_id"]
    S.channel = channel


def speak(text):
    if not S.agent_id:
        print("speak skipped: no active device session")
        return
    payload = {"text": text.encode("utf-8")[:500].decode("utf-8", "ignore"), "priority": "INTERRUPT"}
    try:
        r = httpx.post(_BASE + "/agents/" + S.agent_id + "/speak",
                       json=payload, auth=_AUTH, timeout=15)
        if r.status_code != 200:
            print("agora speak failed:", r.status_code, r.text)
    except Exception as e:
        print("agora speak error:", e)
```

### `server/llm.py`
```python
import datetime
import json
import time
import uuid

import anthropic

import flows
from config import C, E
from state import S

_client = anthropic.Anthropic(api_key=E.LLM_API_KEY)

TOOLS = [
    {"name": "confirm_ok",
     "description": "Call when the user says they are okay or fine after being asked 'Are you okay?'.",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "set_alarm",
     "description": "Set the daily wake-up alarm. time_hhmm is 24-hour time like 06:30.",
     "input_schema": {"type": "object",
                      "properties": {"time_hhmm": {"type": "string"}},
                      "required": ["time_hhmm"]}},
    {"name": "record_checkup",
     "description": "Call once after the user answered the morning check-up question. summary is one short sentence about the user in third person. has_pain is true if they mention any pain, ache or feeling unwell.",
     "input_schema": {"type": "object",
                      "properties": {"summary": {"type": "string"}, "has_pain": {"type": "boolean"}},
                      "required": ["summary", "has_pain"]}},
]


def _system_prompt():
    now = datetime.datetime.now()
    meds = "; ".join(
        s + ": " + ("taken at " + S.meds_taken[s] if s in S.meds_taken else "NOT taken yet")
        for s in C.med_slots)
    pending = ""
    if S.pending_question:
        pending = "What you most recently said to the user without being asked: " + S.pending_question + " "
    return (
        "You are CareBuddy, a warm, patient voice companion for an elderly person. "
        "Speak in one or two short, simple sentences. Never give medical advice or diagnoses; "
        "if the user feels very unwell, say you will let their family know. "
        "Current time: " + now.strftime("%A %H:%M") + ". "
        "Medication status today: " + meds + ". "
        "Wake-up alarm: " + (S.alarm_time or "not set") + ". "
        + pending +
        "Rules: If the user says they are okay after you asked 'Are you okay?', call confirm_ok. "
        "If the user gives a wake-up time, call set_alarm with 24-hour HH:MM. "
        "After the user answers the morning check-up question, call record_checkup once, then say a short "
        "kind goodbye and remind them to bring you along. "
        "If asked whether they took their medication, answer from the medication status above."
    )


def _convert(messages):
    out = []
    for m in messages:
        if m.get("role") not in ("user", "assistant"):
            continue
        c = m.get("content")
        if isinstance(c, list):
            c = " ".join(p.get("text", "") for p in c if isinstance(p, dict))
        if not isinstance(c, str) or not c.strip():
            continue
        out.append({"role": m["role"], "content": c})
    while out and out[0]["role"] != "user":
        out.pop(0)
    if not out or out[-1]["role"] != "user":
        out.append({"role": "user", "content": "Hello"})
    return out


def complete(body):
    msgs = _convert(body.get("messages", []))
    r = None
    for _ in range(3):
        r = _client.messages.create(model=C.llm_model, max_tokens=300,
                                    system=_system_prompt(), tools=TOOLS, messages=msgs)
        if r.stop_reason != "tool_use":
            break
        assistant = []
        results = []
        for b in r.content:
            if b.type == "text":
                assistant.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                assistant.append({"type": "tool_use", "id": b.id, "name": b.name, "input": b.input})
                results.append({"type": "tool_result", "tool_use_id": b.id,
                                "content": flows.on_tool(b.name, b.input)})
        msgs.append({"role": "assistant", "content": assistant})
        msgs.append({"role": "user", "content": results})
    text = "".join(b.text for b in r.content if b.type == "text").strip()
    return text or "Okay."


def sse(text):
    base = {"id": "chatcmpl-" + uuid.uuid4().hex, "object": "chat.completion.chunk",
            "created": int(time.time()), "model": C.llm_model}
    yield "data: " + json.dumps({**base, "choices": [
        {"index": 0, "delta": {"role": "assistant", "content": text}, "finish_reason": None}]}) + "\n\n"
    yield "data: " + json.dumps({**base, "choices": [
        {"index": 0, "delta": {}, "finish_reason": "stop"}]}) + "\n\n"
    yield "data: [DONE]\n\n"


def full(text):
    return {"id": "chatcmpl-" + uuid.uuid4().hex, "object": "chat.completion",
            "created": int(time.time()), "model": C.llm_model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                         "finish_reason": "stop"}]}
```

### `server/main.py`
```python
import time
from dataclasses import asdict

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

import agora
import llm
from config import C, E
from flows import alert, scheduler
from state import S

app = FastAPI()


@app.on_event("startup")
def _startup():
    scheduler.start()


@app.post("/event")
def event(body: dict):
    t = body.get("type")
    if t == "hello":
        S.device_ip = str(body.get("ip", ""))
    elif t == "motion":
        S.moving = bool(body.get("moving", False))
        if S.moving:
            S.last_motion_ts = time.time()
    elif t == "battery":
        S.battery_pct = int(body.get("pct", S.battery_pct))
        S.charging = bool(body.get("charging", False))
    return {"ok": True}


@app.post("/session/start")
def session_start():
    agora.start()
    return {"app_id": E.AGORA_APP_ID, "channel": S.channel, "uid": C.device_uid,
            "agent_uid": C.agent_uid, "conversation_id": S.agent_id}


@app.post("/session/stop")
def session_stop():
    agora.leave()
    return {"ok": True}


@app.post("/v1/chat/completions")
def chat(body: dict, authorization: str = Header(default="")):
    if authorization != "Bearer " + E.LLM_CALLBACK_SECRET:
        raise HTTPException(status_code=401)
    text = llm.complete(body)
    if body.get("stream"):
        return StreamingResponse(llm.sse(text), media_type="text/event-stream")
    return JSONResponse(llm.full(text))


@app.get("/state")
def state():
    return asdict(S)


@app.post("/debug/speak")
def debug_speak(text: str):
    agora.speak(text)
    return {"ok": True}


@app.post("/debug/alert")
def debug_alert(text: str, photos: bool = True):
    alert(text, photos=photos)
    return {"ok": True}
```

**Checkpoint S1 — PUSH** after `device.py qr.py snapshot.py telegram.py agora.py`: `Add server integrations (agora, telegram, snapshot, device, qr)`.
**Checkpoint S2 — PUSH** after `llm.py main.py`: `Add LLM callback and device session API routes`.
Verification you MAY do (no tests): `cd server && python3 -c "import ast,sys;[ast.parse(open(f).read()) for f in sys.argv[1:]]" agora.py llm.py telegram.py snapshot.py device.py qr.py main.py` must print nothing. Do not run the server.

## 4. AGENT S — "server" (part 2: flows)

Each flow module defines exactly one function `tick(now, dt)`; `now` = `time.time()`, `dt` = `datetime.datetime.now()`.
Other modules you import: `agora.speak(text)`, `device.get_jpg()`, `device.buzz(ms)`, `qr.scan(jpg)`,
`from flows import alert, set_pending`, `from state import S`, `from config import C`.
Speech pattern: `set_pending(...)` then `agora.speak(...)`.

### `server/flows/scheduler.py`
```python
import datetime
import threading
import time
import traceback

from config import C
from flows import charge, meds, morning, watchdog
from state import S


def _daily_reset(dt):
    today = dt.strftime("%Y-%m-%d")
    if S.meds_date != today:
        S.meds_date = today
        S.meds_taken = {}
        S.meds_started = []
        S.meds_pending = ""


def _loop():
    while True:
        now = time.time()
        dt = datetime.datetime.now()
        try:
            _daily_reset(dt)
        except Exception:
            traceback.print_exc()
        for mod in (watchdog, meds, morning, charge):
            try:
                mod.tick(now, dt)
            except Exception:
                traceback.print_exc()
        if S.pending_question and now - S.pending_since > 600:
            S.pending_question = ""
        try:
            S.save()
        except Exception:
            traceback.print_exc()
        time.sleep(1)


def start():
    threading.Thread(target=_loop, daemon=True).start()
```

### `server/flows/watchdog.py`
```python
import time

import agora
from config import C
from flows import alert, set_pending
from state import S


def tick(now, dt):
    hm = dt.strftime("%H:%M")
    if not (C.awake_start <= hm < C.awake_end) or S.morning != "idle":
        S.watch_state = "idle"
        S.watch_last_check_ts = now
        return
    if S.watch_state == "asking":
        if S.last_ok_ts > S.watch_ask_ts or S.last_motion_ts > S.watch_ask_ts:
            S.watch_state = "idle"
            S.watch_last_check_ts = now
            set_pending("")
            return
        if now - S.watch_ask_ts >= C.ok_wait_s:
            mins = int((now - S.last_motion_ts) // 60)
            last_ok = time.strftime("%H:%M", time.localtime(S.last_ok_ts)) if S.last_ok_ts else "none yet"
            text = ("No movement for " + str(mins) + " minutes detected, please check in by calling your parent."
                    "\nLast check-in: " + last_ok + "\nDevice battery: " + str(S.battery_pct) + "%")
            alert(text, photos=True, cooldown=True)
            S.watch_state = "idle"
            S.watch_last_check_ts = now
            set_pending("")
        return
    if now - S.watch_last_check_ts >= C.check_interval_s:
        S.watch_last_check_ts = now
        if now - S.last_motion_ts >= C.check_interval_s:
            set_pending("You just asked the user 'Are you okay?' because the device had not moved for several minutes.")
            agora.speak("Are you okay?")
            S.watch_state = "asking"
            S.watch_ask_ts = time.time()
```

### `server/flows/meds.py`
```python
import agora
import device
import qr
from config import C
from flows import alert, set_pending
from state import S


def _expire():
    alert("⚠️ Medication for " + S.meds_pending + " was not confirmed within "
          + str(C.med_window_s // 60) + " minutes.", photos=False)
    S.meds_pending = ""
    set_pending("")


def tick(now, dt):
    hm = dt.strftime("%H:%M")
    if hm in C.med_slots and hm not in S.meds_started:
        if S.meds_pending:
            _expire()
        S.meds_started.append(hm)
        S.meds_pending = hm
        S.meds_pending_since = now
        S.meds_last_nag_ts = now
        S.meds_last_scan_ts = 0.0
        set_pending("You just reminded the user to take their " + hm
                    + " medication and to scan the QR code on the medication cabinet.")
        agora.speak("It is time to take your medication. Please scan the code on your medication cabinet.")
        return
    if not S.meds_pending:
        return
    if now - S.meds_pending_since >= C.med_window_s:
        _expire()
        return
    if now - S.meds_last_scan_ts >= C.qr_scan_interval_s:
        S.meds_last_scan_ts = now
        code = None
        try:
            code = qr.scan(device.get_jpg())
        except Exception:
            code = None
        if code and code.startswith(C.qr_prefix):
            slot = S.meds_pending
            S.meds_taken[slot] = dt.strftime("%H:%M")
            S.meds_pending = ""
            set_pending("")
            agora.speak("Thank you. I have noted that you took your medication.")
            alert("✅ Medication for " + slot + " taken at " + S.meds_taken[slot] + ".", photos=False)
            return
    if now - S.meds_last_nag_ts >= C.med_nag_s:
        S.meds_last_nag_ts = now
        agora.speak("Please remember to take your medication and scan the code on the cabinet.")
```

### `server/flows/morning.py`
```python
import agora
import device
from config import C
from flows import alert, set_pending
from state import S


def _ringing(now):
    if S.last_motion_ts > S.morning_since:
        S.morning = "checkup"
        S.morning_since = now
        set_pending("You just asked the user how they feel this morning and whether they have any pains. "
                    "When they answer, call record_checkup.")
        agora.speak("Good morning! How are you feeling today? Do you have any aches or pains?")
        return
    if now - S.morning_last_ring_ts >= C.alarm_ring_interval_s:
        S.morning_last_ring_ts = now
        device.buzz(1000)
        agora.speak("Good morning! It is time to wake up.")
    if not S.morning_alerted and now - S.morning_since >= C.alarm_no_motion_alert_s:
        S.morning_alerted = True
        alert("Alarm rang " + str(C.alarm_no_motion_alert_s // 60)
              + " minutes ago and the device has not moved. Please check in by calling your parent.",
              photos=True)
    if now - S.morning_since >= C.alarm_max_ring_s:
        S.morning = "idle"


def _checkup(now):
    if now - S.morning_since >= C.checkup_timeout_s:
        alert("Morning check-up: no answer was received from your parent.", photos=False)
        S.morning = "carry"
        S.morning_since = now
        S.morning_last_nag_ts = now
        set_pending("")


def _carry(now):
    if S.last_motion_ts > S.morning_since:
        S.morning = "idle"
        return
    if now - S.morning_last_nag_ts >= C.carry_nag_s:
        S.morning_last_nag_ts = now
        agora.speak("Don't forget to bring me with you!")
    if now - S.morning_since >= C.carry_alert_s:
        alert("The device was left behind after the morning routine: no movement for "
              + str(C.carry_alert_s // 60) + " minutes. Please check in by calling your parent.",
              photos=True)
        S.morning = "idle"


def tick(now, dt):
    hm = dt.strftime("%H:%M")
    today = dt.strftime("%Y-%m-%d")
    if hm == C.bedtime and S.bedtime_date != today:
        S.bedtime_date = today
        if S.alarm_time:
            q = "Your alarm is set for " + S.alarm_time + ". Tell me a new time if you want to change it."
        else:
            q = "What time would you like to wake up tomorrow?"
        set_pending("You just asked the user what time they want to wake up tomorrow. "
                    "When they answer, call set_alarm.")
        agora.speak(q)
    if S.alarm_time and hm == S.alarm_time and S.alarm_fired_date != today and S.morning == "idle":
        S.alarm_fired_date = today
        S.morning = "ringing"
        S.morning_since = now
        S.morning_last_ring_ts = 0.0
        S.morning_alerted = False
    if S.morning == "ringing":
        _ringing(now)
    elif S.morning == "checkup":
        _checkup(now)
    elif S.morning == "carry":
        _carry(now)
```

### `server/flows/charge.py`
```python
import agora
from config import C
from state import S


def tick(now, dt):
    if S.charging:
        return
    if S.battery_pct < C.low_battery_pct and now - S.last_charge_prompt_ts >= C.charge_prompt_interval_s:
        S.last_charge_prompt_ts = now
        agora.speak("My battery is low. Please put me on the charger.")
        return
    hm = dt.strftime("%H:%M")
    today = dt.strftime("%Y-%m-%d")
    if hm == C.charge_bedtime_check and S.charge_bedtime_date != today:
        S.charge_bedtime_date = today
        if S.battery_pct < C.bedtime_battery_pct:
            agora.speak("Before you go to sleep, please put me on the charger.")
```

### `server/README.md` (write these sections, nothing else, max 60 lines)
1. Setup: `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`; `brew install ffmpeg cloudflared`; `cp .env.example .env` and fill it.
2. Run: terminal 1 `cd server && uvicorn main:app --host 0.0.0.0 --port 8000`; terminal 2 `cloudflared tunnel --url http://localhost:8000` → copy the https URL into `.env` `PUBLIC_URL`, restart the server. The device starts the voice session itself (`POST /session/start`) when it boots; its `SERVER_URL` must be the laptop's LAN address, e.g. `http://192.168.1.10:8000`.
3. Fake-device demo curls (use `localhost:8000`): hello `{"type":"hello","ip":"<device ip>"}`; motion moving true/false; battery `{"type":"battery","pct":15,"charging":false}`; `POST /debug/speak?text=hello` (needs a live device session); `POST /debug/alert?text=test`; `GET /state`.
4. Demo shortcuts: edit `config.yaml` (e.g. `check_interval_s: 20`, `ok_wait_s: 10`, `med_slots` = a time 1–2 minutes ahead; set the alarm by voice) then restart.
5. Note: first photo in an alert is the RTSP camera, second is the device camera; either may be missing.

**Checkpoint S3 — PUSH** after `scheduler.py watchdog.py meds.py charge.py`: `Add scheduler, watchdog, medication and charge flows`.
**Checkpoint S4 — PUSH** after `morning.py README.md`: `Add alarm, check-up and carry flows and server README`.
Verification you MAY do: `cd server && python3 -c "import ast,sys;[ast.parse(open(f).read()) for f in sys.argv[1:]]" flows/*.py`. Nothing else.

## 5. AGENT V — "fw-voice" (Agora WebRTC voice on the Mosaico)

**Owns (only):** `firmware/CMakeLists.txt`, `firmware/partitions.csv`, `firmware/sdkconfig.defaults`, `firmware/README.md`,
and in `firmware/main/`: `CMakeLists.txt idf_component.yml Kconfig.projbuild settings.h session_client.h session_client.c
board.c media_sys.c main.c` plus six files **copied** from the Espressif demo (below).
**Do NOT create/edit** `sensors.h events.c motion.c battery.c camera_http.c` (agent H).
**Prereq (lead did it):** sibling checkout `../esp-webrtc-solution` at commit `dc3ab92…`. Verify with
`ls ../esp-webrtc-solution/solutions/agora_demo/main/webrtc.c` — if missing, stop and report.
**Never** run `idf.py` at all, never flash, never install anything.

### Step V1 — copy six files verbatim (run exactly)
```
D=../esp-webrtc-solution/solutions/agora_demo/main
cp $D/agora_auth.c $D/agora_auth.h $D/agora_signaling.c $D/agora_signaling.h $D/webrtc.c $D/common.h firmware/main/
```
Do not edit them. (They include `common.h`, `settings.h`, `network.h`, `sys_state.h`; those come from our `settings.h` and the
demo's `common` component.)

### `firmware/CMakeLists.txt`
```cmake
cmake_minimum_required(VERSION 3.16)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)

list(APPEND EXTRA_COMPONENT_DIRS "${CMAKE_CURRENT_LIST_DIR}/../../esp-webrtc-solution/solutions/common")

project(carebuddy)

# esp_asrc 1.0.1 has a uint32_t/%d diagnostic promoted to an error by IDF.
if(TARGET __idf_espressif__esp_asrc)
    target_compile_options(__idf_espressif__esp_asrc
                           PRIVATE -Wno-error=format)
endif()
```

### `firmware/partitions.csv`
```
# Name,   Type, SubType, Offset,  Size, Flags
nvs,      data, nvs,     0x9000,  0x6000,
phy_init, data, phy,     0xf000,  0x1000,
factory,  app,  factory, 0x10000, 8M,
```

### `firmware/sdkconfig.defaults`
```
CONFIG_IDF_TARGET="esp32s31"
CONFIG_IDF_EXPERIMENTAL_FEATURES=y
CONFIG_COMPILER_OPTIMIZATION_PERF=y
CONFIG_ESPTOOLPY_FLASHSIZE_16MB=y
CONFIG_FREERTOS_HZ=1000
CONFIG_ESP_MAIN_TASK_STACK_SIZE=8192
CONFIG_FREERTOS_USE_TRACE_FACILITY=y
CONFIG_FREERTOS_VTASKLIST_INCLUDE_COREID=y
CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS=y

CONFIG_PARTITION_TABLE_CUSTOM=y
CONFIG_PARTITION_TABLE_CUSTOM_FILENAME="partitions.csv"

# GPIO33 is camera D2 and shares the USB Serial/JTAG D- pad.
CONFIG_ESP_CONSOLE_UART_DEFAULT=y
# CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG is not set
# CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG is not set
# CONFIG_USJ_ENABLE_USB_SERIAL_JTAG is not set

CONFIG_SPIRAM=y
CONFIG_SPIRAM_MODE_OCT=y
CONFIG_SPIRAM_SPEED_250M=y
# CONFIG_SPIRAM_XIP_FROM_PSRAM is not set
CONFIG_SPIRAM_MEMTEST=n
CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL=256
CONFIG_SPIRAM_TRY_ALLOCATE_WIFI_LWIP=y
CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY=y
CONFIG_SPIRAM_ALLOW_NOINIT_SEG_EXTERNAL_MEMORY=y

CONFIG_LWIP_SNTP_MAX_SERVERS=2
CONFIG_LWIP_TCPIP_RECVMBOX_SIZE=64
CONFIG_LWIP_MAX_UDP_PCBS=1024
CONFIG_LWIP_UDP_RECVMBOX_SIZE=64
CONFIG_LWIP_MAX_SOCKETS=16
CONFIG_MBEDTLS_SSL_PROTO_DTLS=y
CONFIG_MBEDTLS_SSL_DTLS_SRTP=y
CONFIG_MBEDTLS_CERTIFICATE_BUNDLE=y
CONFIG_MBEDTLS_EXTERNAL_MEM_ALLOC=y

# CONFIG_AUDIO_ENCODER_G711_SUPPORT is not set
# CONFIG_AUDIO_DECODER_G711_SUPPORT is not set
CONFIG_AUDIO_ENCODER_OPUS_SUPPORT=y
CONFIG_AUDIO_DECODER_OPUS_SUPPORT=y
CONFIG_CODEC_ES8311_SUPPORT=y

CONFIG_MOSAICO_MODULE_CAMERA=y
CONFIG_CAMERA_OV3640=y
CONFIG_CAMERA_OV3640_AUTO_DETECT_DVP_INTERFACE_SENSOR=y
CONFIG_CAMERA_OV3640_DVP_JPEG_1024X768_25FPS=y
CONFIG_CAMERA_OV3640_DVP_DEFAULT_FMT_JPEG_1024X768_25FPS=y
CONFIG_ESP_VIDEO_ENABLE_DVP_VIDEO_DEVICE=y
```

### `firmware/main/CMakeLists.txt`
```cmake
idf_component_register(
    SRCS
        "main.c"
        "board.c"
        "media_sys.c"
        "webrtc.c"
        "agora_auth.c"
        "agora_signaling.c"
        "session_client.c"
        "events.c"
        "motion.c"
        "battery.c"
        "camera_http.c"
    INCLUDE_DIRS "."
    REQUIRES
        av_render
        common
        console
        esp_event
        esp_app_format
        esp_http_client
        esp_http_server
        esp_netif
        esp_timer
        esp_webrtc
        esp_wifi
        esp_driver_jpeg
        espressif__esp_audio_codec
        espressif__esp_capture
        espressif__esp_codec_dev
        mbedtls
        nvs_flash
        espressif__cjson
        webrtc_utils
)
```

### `firmware/main/idf_component.yml`
```yaml
dependencies:
  idf:
    version: ">=5.4.4"
  espressif/esp_peer:
    version: "*"
    override_path: ../../../esp-webrtc-solution/components/esp_peer
  tempotian/av_render:
    version: "*"
    override_path: ../../../esp-webrtc-solution/components/av_render
  tempotian/media_lib_utils:
    version: "*"
    override_path: ../../../esp-webrtc-solution/components/media_lib_utils
  esp_webrtc:
    path: ../../../esp-webrtc-solution/components/esp_webrtc
    version: "*"
  webrtc_utils:
    version: "*"
    path: ../../../esp-webrtc-solution/components/webrtc_utils
  esp-mosaico-bsp:
    path: ../../../esp-mosaico-vibe/submodule/esp-mosaico-bsp/components/esp-mosaico-bsp
  mosaico_module_camera:
    path: ../../../esp-mosaico-vibe/submodule/esp-mosaico-bsp/components/mosaico_module_camera
```

### `firmware/main/Kconfig.projbuild`
```
menu "CareBuddy"

config AGORA_DEMO_APP_ID
    string "Agora App ID"
    default ""

config AGORA_DEMO_APP_CERT
    string "Agora App Certificate"
    default ""

config AGORA_DEMO_WHIP_BASE_URL
    string "Agora WHIP endpoint base URL"
    default "https://ap-webrtc-whip.ap.sd-rtn.com"

config AGORA_DEMO_WIFI_SSID
    string "Wi-Fi SSID (2.4 GHz)"
    default ""

config AGORA_DEMO_WIFI_PASSWORD
    string "Wi-Fi password"
    default ""

config CAREBUDDY_SERVER_URL
    string "Brain server base URL, no trailing slash (e.g. http://192.168.1.10:8000)"
    default "http://192.168.1.10:8000"

endmenu
```

### `firmware/main/settings.h`
```c
#pragma once

#include "sdkconfig.h"

#define AGORA_DEMO_APP_ID        CONFIG_AGORA_DEMO_APP_ID
#define AGORA_DEMO_APP_CERT      CONFIG_AGORA_DEMO_APP_CERT
#define AGORA_DEMO_WHIP_BASE_URL CONFIG_AGORA_DEMO_WHIP_BASE_URL
#define AGORA_DEMO_WIFI_SSID     CONFIG_AGORA_DEMO_WIFI_SSID
#define AGORA_DEMO_WIFI_PASSWORD CONFIG_AGORA_DEMO_WIFI_PASSWORD

#define AGORA_DEMO_AUDIO_SAMPLE_RATE   16000
#define AGORA_DEMO_AUDIO_CHANNELS      1
#define AGORA_DEMO_TOKEN_TTL_SECONDS   600
#define AGORA_DEMO_URL_SIZE            512
#define AGORA_DEMO_TOKEN_SIZE          1536
#define AGORA_DEMO_CHANNEL_SIZE        128
#define AGORA_DEMO_UID_SIZE            65
#define AGORA_DEMO_MIN_VALID_UNIX_TIME 1704067200
```

### `firmware/main/session_client.h`
```c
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
```

### `firmware/main/session_client.c`
```c
#include "session_client.h"

#include <stdio.h>
#include <string.h>

#include "cJSON.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "sdkconfig.h"

#define TAG "SESSION"
#define RESP_MAX 1024

typedef struct {
    char buf[RESP_MAX];
    int len;
} resp_t;

static esp_err_t on_http(esp_http_client_event_t *evt)
{
    resp_t *r = (resp_t *)evt->user_data;
    if (evt->event_id == HTTP_EVENT_ON_DATA && r && evt->data_len > 0) {
        int n = evt->data_len;
        if (r->len + n >= RESP_MAX) {
            n = RESP_MAX - 1 - r->len;
        }
        if (n > 0) {
            memcpy(r->buf + r->len, evt->data, n);
            r->len += n;
            r->buf[r->len] = '\0';
        }
    }
    return ESP_OK;
}

static esp_err_t post(const char *path, const char *body, resp_t *r)
{
    char url[256];
    snprintf(url, sizeof(url), "%s%s", CONFIG_CAREBUDDY_SERVER_URL, path);
    r->len = 0;
    r->buf[0] = '\0';
    esp_http_client_config_t cfg = {
        .url = url,
        .method = HTTP_METHOD_POST,
        .timeout_ms = 30000,
        .event_handler = on_http,
        .user_data = r,
    };
    esp_http_client_handle_t c = esp_http_client_init(&cfg);
    if (!c) {
        return ESP_FAIL;
    }
    esp_http_client_set_header(c, "Content-Type", "application/json");
    esp_http_client_set_post_field(c, body, strlen(body));
    esp_err_t err = esp_http_client_perform(c);
    int status = esp_http_client_get_status_code(c);
    esp_http_client_cleanup(c);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "POST %s failed: %s", path, esp_err_to_name(err));
        return err;
    }
    if (status != 200) {
        ESP_LOGW(TAG, "POST %s returned HTTP %d", path, status);
        return ESP_FAIL;
    }
    return ESP_OK;
}

static void copy_field(cJSON *root, const char *key, char *dst, size_t size)
{
    cJSON *item = cJSON_GetObjectItem(root, key);
    if (cJSON_IsString(item) && item->valuestring) {
        snprintf(dst, size, "%s", item->valuestring);
    } else {
        dst[0] = '\0';
    }
}

esp_err_t session_client_start(session_t *s)
{
    resp_t r;
    esp_err_t err = post("/session/start", "{}", &r);
    if (err != ESP_OK) {
        return err;
    }
    cJSON *root = cJSON_Parse(r.buf);
    if (!root) {
        ESP_LOGW(TAG, "bad JSON from server");
        return ESP_FAIL;
    }
    copy_field(root, "channel", s->channel, sizeof(s->channel));
    copy_field(root, "uid", s->uid, sizeof(s->uid));
    copy_field(root, "agent_uid", s->agent_uid, sizeof(s->agent_uid));
    copy_field(root, "conversation_id", s->conversation_id, sizeof(s->conversation_id));
    cJSON_Delete(root);
    if (s->channel[0] == '\0' || s->uid[0] == '\0') {
        ESP_LOGW(TAG, "server response missing channel/uid");
        return ESP_FAIL;
    }
    return ESP_OK;
}

esp_err_t session_client_stop(const session_t *s)
{
    (void)s;
    resp_t r;
    return post("/session/stop", "{}", &r);
}
```

### `firmware/main/board.c`
```c
#include "bsp/esp_mosaico.h"
#include "common.h"
#include "esp_log.h"

#define TAG "BOARD"

int init_board(void)
{
    ESP_LOGI(TAG, "ESP-Mosaico board ready (audio codecs are opened in media_sys)");
    return 0;
}
```

### `firmware/main/media_sys.c`
```c
#include "media_sys.h"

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
#define MIC_GAIN_DB 32.0f
#define SPEAKER_VOLUME 60

static esp_capture_handle_t capture;
static esp_capture_audio_src_if_t *audio_source;
static av_render_handle_t player;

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
```

### `firmware/main/main.c`
```c
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#include "agora_auth.h"
#include "common.h"
#include "esp_capture.h"
#include "esp_console.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "media_lib_adapter.h"
#include "media_lib_os.h"
#include "sensors.h"
#include "session_client.h"
#include "webrtc_utils_time.h"

#define TAG "CAREBUDDY"
#define WIFI_RETRY_INTERVAL_US (5LL * 1000 * 1000)
#define WIFI_IP_TIMEOUT_US (15LL * 1000 * 1000)
#define SESSION_RETRY_INTERVAL_US (5LL * 1000 * 1000)
#define SESSION_TASK_STACK_SIZE (16 * 1024)
#define SESSION_TASK_PRIORITY 10
#define SESSION_TASK_CORE 0

static char session_url[AGORA_DEMO_URL_SIZE];
static char session_token[AGORA_DEMO_TOKEN_SIZE];
static session_t s_conv;
static volatile bool s_conv_active;
static volatile bool auto_start = true;
static volatile bool session_starting;
static bool sensors_started;

static void thread_scheduler(const char *name, media_lib_thread_cfg_t *cfg)
{
    if (strcmp(name, "aenc_0") == 0) {
        cfg->stack_size = 40 * 1024;
        cfg->priority = 10;
        cfg->core_id = 1;
    } else if (strcmp(name, "AUD_SRC") == 0) {
        cfg->stack_size = 40 * 1024;
        cfg->priority = 15;
    } else if (strcmp(name, "Adec") == 0) {
        cfg->stack_size = 40 * 1024;
        cfg->priority = 15;
        cfg->core_id = 0;
    } else if (strcmp(name, "pc_task") == 0) {
        cfg->stack_size = 25 * 1024;
        cfg->priority = 18;
        cfg->core_id = 1;
    }
}

static void capture_scheduler(const char *name,
                              esp_capture_thread_schedule_cfg_t *cfg)
{
    media_lib_thread_cfg_t thread_cfg = {
        .stack_size = cfg->stack_size,
        .priority = cfg->priority,
        .core_id = cfg->core_id,
    };
    cfg->stack_in_ext = true;
    thread_scheduler(name, &thread_cfg);
    cfg->stack_size = thread_cfg.stack_size;
    cfg->priority = thread_cfg.priority;
    cfg->core_id = thread_cfg.core_id;
}

static void stop_conversation(void)
{
    if (s_conv_active) {
        s_conv_active = false;
        session_client_stop(&s_conv);
    }
}

static int create_and_start_session(void)
{
    static bool sntp_initialized;
    if (!sntp_initialized) {
        if (webrtc_utils_time_sync_init() != ESP_OK) {
            ESP_LOGE(TAG, "Failed to initialize SNTP");
            return -1;
        }
        sntp_initialized = true;
    }
    webrtc_utils_wait_for_time_sync(15000);
    if (time(NULL) < AGORA_DEMO_MIN_VALID_UNIX_TIME) {
        ESP_LOGE(TAG, "SNTP has not supplied a valid time");
        return -1;
    }

    if (session_client_start(&s_conv) != ESP_OK) {
        ESP_LOGE(TAG, "Server session start failed");
        return -1;
    }
    s_conv_active = true;
    ESP_LOGI(TAG, "Starting channel=%s uid=%s agent_uid=%s",
             s_conv.channel, s_conv.uid, s_conv.agent_uid);
    if (agora_auth_create_session(s_conv.channel, s_conv.uid,
                                  session_url, sizeof(session_url),
                                  session_token, sizeof(session_token)) != 0) {
        stop_conversation();
        return -1;
    }
    int start_ret = start_webrtc(session_url, session_token);
    if (start_ret != 0) {
        stop_conversation();
    }
    return start_ret;
}

static void session_start_task(void *argument)
{
    (void)argument;
    int ret = create_and_start_session();
    if (ret != 0) {
        ESP_LOGW(TAG, "Duplex session start failed: %d", ret);
    }
    session_starting = false;
    media_lib_thread_destroy(NULL);
}

static bool start_session_async(void)
{
    if (session_starting || !network_is_connected()) {
        return false;
    }
    session_starting = true;
    BaseType_t ret = xTaskCreatePinnedToCoreWithCaps(
        session_start_task, "start", SESSION_TASK_STACK_SIZE, NULL,
        SESSION_TASK_PRIORITY, NULL, SESSION_TASK_CORE,
        MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    if (ret != pdPASS) {
        session_starting = false;
        ESP_LOGE(TAG, "Failed to create internal-RAM session task: %d", (int)ret);
        return false;
    }
    return true;
}

static int stop_active_session(void)
{
    int ret = stop_webrtc();
    stop_conversation();
    return ret;
}

static void sensors_task(void *arg)
{
    (void)arg;
    motion_start();
    battery_start();
    send_hello();
    if (camera_http_start() != ESP_OK) {
        ESP_LOGE(TAG, "camera http start failed");
    }
    vTaskDelete(NULL);
}

static int start_command(int argc, char **argv)
{
    (void)argc;
    (void)argv;
    auto_start = true;
    stop_active_session();
    if (session_starting) {
        return 0;
    }
    return start_session_async() ? 0 : -1;
}

static int stop_command(int argc, char **argv)
{
    (void)argc;
    (void)argv;
    auto_start = false;
    return stop_active_session();
}

static int info_command(int argc, char **argv)
{
    (void)argc;
    (void)argv;
    sys_state_show();
    query_webrtc();
    media_sys_query();
    return 0;
}

static int wifi_command(int argc, char **argv)
{
    if (argc < 2) {
        ESP_LOGE(TAG, "Usage: wifi <ssid> [password]");
        return -1;
    }
    return network_connect_wifi(argv[1], argc > 2 ? argv[2] : NULL);
}

static int init_console(void)
{
    esp_console_repl_t *repl = NULL;
    esp_console_repl_config_t repl_cfg = ESP_CONSOLE_REPL_CONFIG_DEFAULT();
    repl_cfg.prompt = "carebuddy>";
    repl_cfg.task_stack_size = 10 * 1024;
    repl_cfg.task_priority = 22;
    repl_cfg.max_cmdline_length = 1024;

    esp_console_dev_uart_config_t device_cfg = ESP_CONSOLE_DEV_UART_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_console_new_repl_uart(&device_cfg, &repl_cfg, &repl));

    const esp_console_cmd_t commands[] = {
        {.command = "start", .help = "Start a fresh duplex session", .func = start_command},
        {.command = "stop", .help = "Stop automatic session handling", .func = stop_command},
        {.command = "i", .help = "Show system status", .func = info_command},
        {.command = "wifi", .help = "wifi <ssid> [password]", .func = wifi_command},
    };
    for (size_t i = 0; i < sizeof(commands) / sizeof(commands[0]); ++i) {
        ESP_ERROR_CHECK(esp_console_cmd_register(&commands[i]));
    }
    ESP_ERROR_CHECK(esp_console_start_repl(repl));
    return 0;
}

static int network_event_handler(bool connected)
{
    ESP_LOGI(TAG, "Network %s", connected ? "connected" : "disconnected");
    return 0;
}

void app_main(void)
{
    esp_log_level_set("*", ESP_LOG_INFO);
    media_lib_add_default_adapter();
    esp_capture_set_thread_scheduler(capture_scheduler);
    media_lib_thread_set_schedule_cb(thread_scheduler);

    if (init_board() != 0 || media_sys_buildup() != 0) {
        ESP_LOGE(TAG, "Board or audio initialization failed");
        return;
    }
    init_console();
    network_init(AGORA_DEMO_WIFI_SSID, AGORA_DEMO_WIFI_PASSWORD, network_event_handler);

    int64_t next_wifi_retry_us = esp_timer_get_time() + WIFI_RETRY_INTERVAL_US;
    int64_t next_session_retry_us = 0;
    int64_t associated_since_us = 0;

    while (true) {
        media_lib_thread_sleep(2000);
        int64_t now_us = esp_timer_get_time();
        if (!network_is_connected()) {
            if (!session_starting) {
                stop_webrtc();
            }
            next_session_retry_us = 0;
            if (now_us >= next_wifi_retry_us) {
                next_wifi_retry_us = now_us + WIFI_RETRY_INTERVAL_US;
                wifi_ap_record_t ap_info;
                if (esp_wifi_sta_get_ap_info(&ap_info) == ESP_OK) {
                    if (associated_since_us == 0) {
                        associated_since_us = now_us;
                    } else if (now_us - associated_since_us >= WIFI_IP_TIMEOUT_US) {
                        ESP_LOGW(TAG, "Wi-Fi has no IP; reconnecting");
                        esp_wifi_disconnect();
                        associated_since_us = 0;
                    }
                } else {
                    associated_since_us = 0;
                    esp_err_t ret = esp_wifi_connect();
                    ESP_LOGW(TAG, "Wi-Fi reconnect: %s", esp_err_to_name(ret));
                }
            }
            continue;
        }

        associated_since_us = 0;
        next_wifi_retry_us = now_us + WIFI_RETRY_INTERVAL_US;
        if (!sensors_started) {
            sensors_started = true;
            xTaskCreate(sensors_task, "sensors", 8192, NULL, 3, NULL);
        }
        if (!auto_start) {
            continue;
        }
        query_webrtc();
        if (!session_starting && webrtc_needs_restart() &&
            now_us >= next_session_retry_us) {
            stop_active_session();
            start_session_async();
            next_session_retry_us = now_us + SESSION_RETRY_INTERVAL_US;
        }
    }
}
```

### `firmware/README.md` (max 15 lines)
Needs sibling dirs `../esp-mosaico-vibe` and `../esp-webrtc-solution` (commit dc3ab92…). Steps:
`cd firmware && idf.py --preview set-target esp32s31 && idf.py menuconfig` (CareBuddy menu: App ID, App Cert, WHIP URL,
Wi-Fi, server URL) `&& idf.py build`. Flash/install ONLY via `python mosaico.py` per `../esp-mosaico-vibe/docs/mosaico-cli.md`
(link `firmware` into `esp-mosaico-vibe/projects/carebuddy`). Camera board in LEFT slot; console is UART. Voice session is
started by the server (`/session/start`); no pairing code.

**Checkpoint V1 — PUSH** after Step V1 and the config files (`CMakeLists.txt partitions.csv sdkconfig.defaults main/CMakeLists.txt
main/idf_component.yml main/Kconfig.projbuild main/settings.h` + the six copied files): `Add firmware build config and Agora WHIP demo files`.
**Checkpoint V2 — PUSH** after `session_client.* board.c media_sys.c main.c README.md`: `Add Mosaico audio glue, server session client and main loop`.

## 6. AGENT H — "fw-sensors" (motion, battery, camera HTTP, event posting)

**Owns (only):** `firmware/main/events.c`, `firmware/main/motion.c`, `firmware/main/battery.c`, `firmware/main/camera_http.c`.
`firmware/main/sensors.h` already exists (lead step 0) — read it, do not edit it. Never touch other firmware files (agent V).
Reference only (read, never edit): `../esp-mosaico-vibe/submodule/esp-mosaico-bsp/examples/{wifi_http_cam,imu_gesture}`.
**Never** run `idf.py`, never flash, never install anything. Wi-Fi is handled by agent V's code; the server URL comes from
`CONFIG_CAREBUDDY_SERVER_URL` (defined in agent V's Kconfig).

### `firmware/main/events.c`
```c
#include <stdio.h>
#include <string.h>

#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "sdkconfig.h"
#include "sensors.h"

static const char *TAG = "events";

const char *net_ip_str(void)
{
    static char ip[16];
    esp_netif_t *n = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
    esp_netif_ip_info_t info;
    if (n && esp_netif_get_ip_info(n, &info) == ESP_OK) {
        snprintf(ip, sizeof(ip), IPSTR, IP2STR(&info.ip));
    } else {
        ip[0] = '\0';
    }
    return ip;
}

esp_err_t events_post(const char *json)
{
    char url[192];
    snprintf(url, sizeof(url), "%s/event", CONFIG_CAREBUDDY_SERVER_URL);
    esp_http_client_config_t cfg = {
        .url = url,
        .method = HTTP_METHOD_POST,
        .timeout_ms = 3000,
    };
    esp_http_client_handle_t c = esp_http_client_init(&cfg);
    if (!c) {
        return ESP_FAIL;
    }
    esp_http_client_set_header(c, "Content-Type", "application/json");
    esp_http_client_set_post_field(c, json, strlen(json));
    esp_err_t err = esp_http_client_perform(c);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "post failed: %s", esp_err_to_name(err));
    }
    esp_http_client_cleanup(c);
    return err;
}

void send_hello(void)
{
    char body[96];
    snprintf(body, sizeof(body), "{\"type\":\"hello\",\"ip\":\"%s\"}", net_ip_str());
    events_post(body);
}
```

### `firmware/main/motion.c`
```c
#include <math.h>
#include <stdio.h>

#include "sensors.h"
#include "bsp/esp_mosaico.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define SAMPLE_MS        100
#define WINDOW_SAMPLES   50
#define MOVING_JERK_G    0.015f

static const char *TAG = "motion";

static void motion_task(void *arg)
{
    const bsp_imu_config_t cfg = BSP_IMU_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(bsp_imu_init());
    ESP_ERROR_CHECK(bsp_imu_start(&cfg));
    vTaskDelay(pdMS_TO_TICKS(200));

    float prev = 1.0f;
    while (true) {
        float sum = 0.0f;
        int n = 0;
        for (int i = 0; i < WINDOW_SAMPLES; i++) {
            float x = 0, y = 0, z = 0;
            if (bsp_imu_get_accel(&x, &y, &z) == ESP_OK) {
                float mag = sqrtf(x * x + y * y + z * z);
                sum += fabsf(mag - prev);
                prev = mag;
                n++;
            }
            vTaskDelay(pdMS_TO_TICKS(SAMPLE_MS));
        }
        float score = n ? sum / n : 0.0f;
        char body[96];
        snprintf(body, sizeof(body), "{\"type\":\"motion\",\"moving\":%s,\"score\":%.4f}",
                 score > MOVING_JERK_G ? "true" : "false", score);
        ESP_LOGI(TAG, "%s", body);
        events_post(body);
    }
}

void motion_start(void)
{
    xTaskCreate(motion_task, "motion", 6144, NULL, 5, NULL);
}
```

### `firmware/main/battery.c`
```c
#include <stdio.h>

#include "sensors.h"
#include "bsp/esp_mosaico.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define BATTERY_PERIOD_MS 60000
#define CHARGING_MIN_MA   5

static const char *TAG = "battery";

static void battery_task(void *arg)
{
    while (bsp_battery_init() != ESP_OK) {
        ESP_LOGW(TAG, "gauge init failed, retrying");
        vTaskDelay(pdMS_TO_TICKS(2000));
    }
    while (true) {
        bsp_battery_status_t st;
        if (bsp_battery_read(&st) == ESP_OK) {
            bool charging = st.current_ma > CHARGING_MIN_MA;
            char body[96];
            snprintf(body, sizeof(body), "{\"type\":\"battery\",\"pct\":%u,\"charging\":%s}",
                     (unsigned)st.state_of_charge, charging ? "true" : "false");
            ESP_LOGI(TAG, "%s current_ma=%d mv=%d", body, (int)st.current_ma, (int)st.voltage_mv);
            events_post(body);
        }
        vTaskDelay(pdMS_TO_TICKS(BATTERY_PERIOD_MS));
    }
}

void battery_start(void)
{
    xTaskCreate(battery_task, "battery", 6144, NULL, 4, NULL);
}
```

### `firmware/main/camera_http.c`
Build this file by **copying from** `../esp-mosaico-vibe/submodule/esp-mosaico-bsp/examples/wifi_http_cam/main/main.c`
these items **byte-for-byte**: the `#include` block, `JPEG_QUALITY`, `JPEG_TIMEOUT_MS`, `CAMERA_RETRY_DELAY_MS`
defines, `app_context_t` typedef, `s_app`, `camera_wait_and_open()`, `app_buffers_init()`, `capture_jpeg()`, `handle_jpg()`.
**Do not copy:** `wifi_softap_start`, `INDEX_HTML`, `handle_index`, `handle_stream`, `STREAM_BOUNDARY`, `WIFI_AP_*`, `app_main`.
Set `static const char *TAG = "camera_http";`. Add `#include "sensors.h"`, `#include "bsp/esp_mosaico.h"`, `#include <stdlib.h>`,
`#include "esp_timer.h"`. Then append exactly:
```c
static esp_err_t handle_status(httpd_req_t *req)
{
    char body[96];
    snprintf(body, sizeof(body), "{\"ip\":\"%s\",\"uptime\":%lld}", net_ip_str(),
             (long long)(esp_timer_get_time() / 1000000));
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_send(req, body, HTTPD_RESP_USE_STRLEN);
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
    ESP_RETURN_ON_ERROR(httpd_register_uri_handler(s_app.http, &buzz_uri), TAG, "/buzz");
    return ESP_OK;
}
```


**Checkpoint H1 — PUSH** after `events.c motion.c battery.c`: `Add firmware event posting, motion and battery reporting`.
**Checkpoint H2 — PUSH** after `camera_http.c`: `Add firmware camera snapshot and buzz HTTP endpoints`.

## 7. Execution order

1. **Lead step 0** (§2): create files, clone `../esp-webrtc-solution`, push. Verify `ls ../esp-webrtc-solution/solutions/agora_demo/main/webrtc.c`.
2. Lead spawns agents **S, V, H in parallel** with the prompts in §8.
3. When all three report: lead runs `git pull --rebase origin main`, reads `git log --stat`, then:
   - Python: `python3 -c "import ast,sys;[ast.parse(open(f).read()) for f in sys.argv[1:]]" server/*.py server/flows/*.py`.
   - Firmware build, **only if** `command -v idf.py` succeeds and `git -C "$IDF_PATH" rev-parse HEAD` equals
     `7b9cc1ac79f865983f59bb8ff3ff43eb74ff1dbe` (SDK-pinned): `cd firmware && idf.py --preview set-target esp32s31 && idf.py build`.
     Lead fixes compile errors in the smallest way and pushes `Fix firmware build errors`. If the environment is not
     present, say "firmware not built".
4. **User-only Phase 3 (hardware, keys) — this live run is the acceptance gate; nothing here is verified until then:**
   - `agora project use 3nCou_FJB`; `agora project feature enable convoai`; `agora project env write server/.env --with-secrets`
     (App ID + Cert); add Customer Key/Secret (Console → RESTful API), `AGORA_PIPELINE_ID` (Studio agent CareMate → Embed),
     `LLM_API_KEY`, `LLM_CALLBACK_SECRET`, Telegram token/chat id, `RTSP_URL`, `DEVICE_URL`; `brew install ffmpeg cloudflared`.
   - Run server + `cloudflared tunnel`; set `PUBLIC_URL`; restart.
   - `idf.py menuconfig` (CareBuddy menu), build, flash via `python mosaico.py` (see `firmware/README.md`).
   - Watch UART for: `Starting channel=… uid=mosaico-1`, `WebRTC connected`, then speak to the device.
   Known unverified items, check in this order: (1) Agora accepts `pipeline_id` + our `llm` override + `enable_string_uid`;
   (2) `buildTokenWithAccount` token accepted for the agent; (3) mono ES8311 mic opens at 16 kHz mono in `esp_capture`
   (if not, report the UART error); (4) echo/feedback without AEC (lower `SPEAKER_VOLUME` in `media_sys.c`); (5) BQ27220
   `current_ma` sign; (6) motion threshold `MOVING_JERK_G`; (7) esp-webrtc-solution compiles on the SDK-pinned IDF.

## 8. Spawn prompts (copy verbatim)

**Agent S:** `You are Agent S (server). Repo: /Users/mikhail/Desktop/Projects/Hackathons/physical-ai-hackathon. Read docs/IMPLEMENTATION.md sections 0, 1, 3 and 4 completely (section 2 is read-only context), then execute sections 3 and 4 exactly: create only the files listed there with the exact given content, do the four PUSH checkpoints (S1–S4) exactly as section 0 rule 5 says. No tests. No decisions: if anything is unclear, stop and report it.`

**Agent V:** `You are Agent V (fw-voice). Repo: /Users/mikhail/Desktop/Projects/Hackathons/physical-ai-hackathon. Read docs/IMPLEMENTATION.md sections 0, 1 and 5 completely, then execute section 5 exactly: run the one cp command in Step V1, create only the listed files with the exact given content, do the two PUSH checkpoints exactly as section 0 rule 5 says. Never run idf.py, never flash, never install anything. No tests. No decisions: if anything is unclear, stop and report it.`

**Agent H:** `You are Agent H (fw-sensors). Repo: /Users/mikhail/Desktop/Projects/Hackathons/physical-ai-hackathon. Read docs/IMPLEMENTATION.md sections 0, 1 and 6 completely, then execute section 6 exactly: create only events.c, motion.c, battery.c, camera_http.c in firmware/main (camera_http.c per its copy instructions plus the appended code), do the two PUSH checkpoints exactly as section 0 rule 5 says. Never run idf.py, never flash, never install anything. No tests. No decisions: if anything is unclear, stop and report it.`
