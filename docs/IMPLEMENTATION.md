# CareBuddy — mechanical implementation plan

Supersedes `docs/PLAN.md` wherever they differ (file names, Agora paths, audio endpoint). Read `docs/PLAN.md`
only for background. **Every decision is already made here. If something is not covered: do NOT guess, do NOT
add features. Stop and write the question in your final message.**

## 0. Rules for ALL agents (read first, obey literally)

1. NO TESTS. Do not create test files, test dirs, pytest config, mocks, or fixtures. Implementation only.
2. Only create/edit files in YOUR ownership list (§ for your agent). Never touch another agent's files. If a
   file you need from another agent is missing, code against the signature in §2 and move on.
3. Copy code blocks given in this document **verbatim**. Do not "improve", rename, reformat, add logging,
   add type hints, add docstrings, add error handling that is not shown.
4. Do not add dependencies beyond `server/requirements.txt` (Python) or the files named for firmware.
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
6. Python: 3.10+, **fully synchronous** code (no `async def` in your modules except where §4 shows it). All
   modules are flat files inside `server/`, imported by bare name (`import agora`, `from state import S`).
   Run server from `server/`: `uvicorn main:app --host 0.0.0.0 --port 8000`.
7. Secrets only from env via `config.E`. Never print or commit secrets. Never invent keys.
8. Final message: list files created, the commit hashes pushed, and anything you could not do. No essays.

## 1. Fixed decisions (do not revisit)

| Topic | Decision |
|---|---|
| Voice endpoint | Browser page `server/static/client.html` (Agora Web SDK) on the laptop at `http://localhost:8000/client.html`. Device-side Agora RTC is OUT OF SCOPE. (getUserMedia only works on localhost/https, so open it on the laptop that runs the server.) |
| Agora ConvoAI | REST base `https://api.agora.io/api/conversational-ai-agent/v2/projects/{APP_ID}`; Basic auth = (`AGORA_CUSTOMER_KEY`, `AGORA_CUSTOMER_SECRET`); join `POST /join`; speak `POST /agents/{agent_id}/speak`; leave `POST /agents/{agent_id}/leave`. ASR vendor `ares` `en-US`. TTS vendor `microsoft` (Azure key+region). LLM = our server, `style: openai`. |
| Public URL | Agora cloud must reach our server. User runs `cloudflared tunnel --url http://localhost:8000` and puts the printed `https://….trycloudflare.com` in `.env` as `PUBLIC_URL`. |
| LLM | Anthropic API, model `claude-haiku-4-5-20251001`, non-streaming call, result sent to Agora as one SSE chunk. |
| Movement | = BMI270 says the device moved. `moving` per 5 s window: mean abs change of accel magnitude between 100 ms samples > 0.015 g. |
| Charging | `charging = battery current_ma > 5` (BQ27220: positive = charging). Firmware logs current each minute so the user can flip it if reversed. |
| Server threading | One daemon thread runs the 1-second scheduler. FastAPI routes are plain `def`. All I/O is blocking `httpx`. |
| Time | Server local time, `HH:MM` strings, `datetime.datetime.now()`. |
| Firmware layout | Single `main` component, several `.c` files. No `app_*` components, no UI, no display init. Not created from the `hello_world` template. |
| Firmware path to SDK | `firmware/` is at `<Hackathons>/physical-ai-hackathon/firmware`; SDK is the sibling `<Hackathons>/esp-mosaico-vibe`. |
| Alerts | One helper `flows.alert()`. Photos = RTSP frame (if `RTSP_URL` set and ffmpeg works) then device camera frame (if device reachable). |
| First-alert wording | `No movement for {mins} minutes detected, please check in by calling your parent.` (+ last check-in + battery lines). `mins` = real minutes since last device movement. |

## 2. LEAD STEP 0 (done by the lead BEFORE the agents start; agents never edit these files)

Create exactly these files, commit "Add server skeleton", push. Then spawn the agents.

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
channel: "carebuddy"
device_uid: 1
agent_uid: 100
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
    "AGORA_APP_ID", "AGORA_APP_CERT", "AGORA_CUSTOMER_KEY", "AGORA_CUSTOMER_SECRET",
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
(also create empty dir `server/static/`, with a `.gitkeep`.)

## 3. AGENT B — "server-core"

**Owns (only these):** `server/agora.py`, `server/llm.py`, `server/telegram.py`, `server/snapshot.py`,
`server/device.py`, `server/qr.py`, `server/main.py`, `server/static/client.html`.
**Needs:** Lead step 0 already pushed (`git pull --rebase origin main` first).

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

import httpx
from agora_token_builder import RtcTokenBuilder

from config import C, E
from state import S

_BASE = "https://api.agora.io/api/conversational-ai-agent/v2/projects/" + E.AGORA_APP_ID
_AUTH = (E.AGORA_CUSTOMER_KEY, E.AGORA_CUSTOMER_SECRET)


def make_token(uid):
    expire = int(time.time()) + 86400
    return RtcTokenBuilder.buildTokenWithUid(
        E.AGORA_APP_ID, E.AGORA_APP_CERT, C.channel, int(uid), 1, expire)


def leave():
    if not S.agent_id:
        return
    try:
        httpx.post(_BASE + "/agents/" + S.agent_id + "/leave", auth=_AUTH, timeout=15)
    except Exception as e:
        print("agora leave failed:", e)
    S.agent_id = ""


def start():
    leave()
    body = {
        "name": "carebuddy-" + str(int(time.time())),
        "properties": {
            "channel": C.channel,
            "token": make_token(C.agent_uid),
            "agent_rtc_uid": str(C.agent_uid),
            "remote_rtc_uids": [str(C.device_uid)],
            "idle_timeout": C.agent_idle_timeout_s,
            "llm": {
                "url": E.PUBLIC_URL.rstrip("/") + "/v1/chat/completions",
                "api_key": E.LLM_CALLBACK_SECRET,
                "style": "openai",
                "system_messages": [{"role": "system", "content": "You are CareBuddy."}],
                "input_modalities": ["text"],
                "params": {"model": C.llm_model},
            },
            "asr": {"vendor": "ares", "language": C.asr_language},
            "tts": {
                "vendor": "microsoft",
                "params": {"key": E.AZURE_TTS_KEY, "region": E.AZURE_TTS_REGION,
                           "voice_name": C.tts_voice},
            },
        },
    }
    r = httpx.post(_BASE + "/join", json=body, auth=_AUTH, timeout=20)
    if r.status_code != 200:
        print("agora join failed:", r.status_code, r.text)
        raise RuntimeError("agora join failed")
    S.agent_id = r.json()["agent_id"]


def speak(text):
    payload = {"text": text.encode("utf-8")[:500].decode("utf-8", "ignore"), "priority": "INTERRUPT"}
    for attempt in range(2):
        try:
            if not S.agent_id:
                start()
            r = httpx.post(_BASE + "/agents/" + S.agent_id + "/speak",
                           json=payload, auth=_AUTH, timeout=15)
            if r.status_code == 200:
                return
            print("agora speak failed:", r.status_code, r.text)
        except Exception as e:
            print("agora speak error:", e)
        S.agent_id = ""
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
import os
import time
from dataclasses import asdict

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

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


@app.get("/rtc/token")
def rtc_token():
    return {"app_id": E.AGORA_APP_ID, "channel": C.channel, "uid": C.device_uid,
            "token": agora.make_token(C.device_uid)}


@app.post("/agent/start")
def agent_start():
    agora.start()
    return {"agent_id": S.agent_id}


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


app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(os.path.abspath(__file__)), "static"),
                           html=True), name="static")
```
### `server/static/client.html`
```html
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CareBuddy Audio</title>
<script src="https://download.agora.io/sdk/release/AgoraRTC_N.js"></script>
<style>body{font-family:sans-serif;max-width:480px;margin:40px auto;text-align:center}
button{font-size:24px;padding:16px 32px}pre{text-align:left}</style>
</head>
<body>
<h1>CareBuddy</h1>
<button id="go">Connect voice</button>
<pre id="log"></pre>
<script>
const log = (m) => { document.getElementById("log").textContent += m + "\n"; };
document.getElementById("go").onclick = async () => {
  try {
    const t = await (await fetch("/rtc/token")).json();
    const client = AgoraRTC.createClient({ mode: "rtc", codec: "vp8" });
    client.on("user-published", async (user, type) => {
      await client.subscribe(user, type);
      if (type === "audio") { user.audioTrack.play(); log("agent audio playing"); }
    });
    await client.join(t.app_id, t.channel, t.token, t.uid);
    const mic = await AgoraRTC.createMicrophoneAudioTrack();
    await client.publish([mic]);
    log("joined channel, mic published");
    const r = await fetch("/agent/start", { method: "POST" });
    log("agent start: " + r.status);
  } catch (e) { log("error: " + e); }
};
</script>
</body>
</html>
```

**Checkpoint B1 — PUSH** after `device.py qr.py snapshot.py telegram.py agora.py`: message `Add server integrations (agora, telegram, snapshot, device, qr)`.
**Checkpoint B2 — PUSH** after `llm.py main.py static/client.html`: message `Add LLM callback, API routes and web audio client`.
Verification you MAY do (no tests): `cd server && python -c "import ast,sys;[ast.parse(open(f).read()) for f in sys.argv[1:]]" agora.py llm.py telegram.py snapshot.py device.py qr.py main.py` must print nothing. Do not run the server (no keys, no flows yet).

## 4. AGENT C — "flows"

**Owns (only these):** `server/flows/scheduler.py`, `server/flows/watchdog.py`, `server/flows/meds.py`,
`server/flows/morning.py`, `server/flows/charge.py`, `server/README.md`.
Do NOT edit `server/flows/__init__.py` (lead owns it). Each flow module defines exactly one function
`tick(now, dt)`; `now` = `time.time()`, `dt` = `datetime.datetime.now()`. Other modules you import:
`agora.speak(text)`, `device.get_jpg()`, `device.buzz(ms)`, `qr.scan(jpg)`, `from flows import alert, set_pending`,
`from state import S`, `from config import C`. Exact calling pattern for speech: `set_pending(...)` then `agora.speak(...)`.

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
2. Run: terminal 1 `cd server && uvicorn main:app --host 0.0.0.0 --port 8000`; terminal 2 `cloudflared tunnel --url http://localhost:8000` → copy the https URL into `.env` `PUBLIC_URL`, restart server; open `http://localhost:8000/client.html`, click Connect.
3. Fake-device demo curls (use `localhost:8000`): hello `{"type":"hello","ip":"<device ip>"}`; motion moving true/false; battery `{"type":"battery","pct":15,"charging":false}`; `POST /debug/speak?text=hello`; `POST /debug/alert?text=test`; `GET /state`.
4. Demo shortcuts: edit `config.yaml` (e.g. `check_interval_s: 20`, `ok_wait_s: 10`, `med_slots` = a time 1–2 minutes ahead, `alarm` via voice) then restart.
5. Note: first photo in an alert is the RTSP camera, second is the device camera; either may be missing.

**Checkpoint C1 — PUSH** after `scheduler.py watchdog.py meds.py charge.py`: `Add scheduler, watchdog, medication and charge flows`.
**Checkpoint C2 — PUSH** after `morning.py README.md`: `Add alarm, check-up and carry flows and server README`.
Verification you MAY do: `python -c "import ast,sys;[ast.parse(open(f).read()) for f in sys.argv[1:]]" flows/*.py`. Nothing else.

## 5. AGENT A — "firmware"

**Owns (only):** everything under `firmware/`. Reference only (read, never edit):
`../esp-mosaico-vibe/submodule/esp-mosaico-bsp/examples/{wifi_http_cam,imu_gesture}` and
`../esp-mosaico-vibe/AGENTS.md`.
**Never** run `idf.py flash`, `idf.py app-flash`, or esptool; never touch the device (user flashes later via `python mosaico.py`).
**Never install** ESP-IDF or anything. Build is attempted only if `idf.py` already exists on PATH (see end).

### `firmware/CMakeLists.txt`
```cmake
cmake_minimum_required(VERSION 3.16)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(carebuddy)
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
CONFIG_COMPILER_OPTIMIZATION_SIZE=y
CONFIG_ESPTOOLPY_FLASHSIZE_16MB=y
CONFIG_FREERTOS_HZ=1000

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
CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL=4096
CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY=y
CONFIG_SPIRAM_ALLOW_NOINIT_SEG_EXTERNAL_MEMORY=y

CONFIG_MOSAICO_MODULE_CAMERA=y
CONFIG_CAMERA_OV3640=y
CONFIG_CAMERA_OV3640_AUTO_DETECT_DVP_INTERFACE_SENSOR=y
CONFIG_CAMERA_OV3640_DVP_JPEG_1024X768_25FPS=y
CONFIG_CAMERA_OV3640_DVP_DEFAULT_FMT_JPEG_1024X768_25FPS=y
CONFIG_ESP_VIDEO_ENABLE_DVP_VIDEO_DEVICE=y

CONFIG_LWIP_MAX_SOCKETS=16
```

### `firmware/main/CMakeLists.txt`
```cmake
idf_component_register(
    SRCS "main.c" "wifi.c" "events.c" "motion.c" "battery.c" "camera_http.c"
    INCLUDE_DIRS "."
    PRIV_REQUIRES
        esp_wifi
        esp_http_server
        esp_http_client
        nvs_flash
        esp_netif
        esp_event
        esp_timer
        esp_driver_jpeg
)
```

### `firmware/main/idf_component.yml`
```yaml
dependencies:
  idf:
    version: ">=6.2"

  esp-mosaico-bsp:
    path: ../../../esp-mosaico-vibe/submodule/esp-mosaico-bsp/components/esp-mosaico-bsp

  mosaico_module_camera:
    path: ../../../esp-mosaico-vibe/submodule/esp-mosaico-bsp/components/mosaico_module_camera
```

### `firmware/main/Kconfig.projbuild`
```
menu "CareBuddy"

    config CAREBUDDY_WIFI_SSID
        string "Wi-Fi SSID"
        default "myssid"

    config CAREBUDDY_WIFI_PASS
        string "Wi-Fi password"
        default "mypassword"

    config CAREBUDDY_SERVER_URL
        string "Brain server base URL (no trailing slash)"
        default "http://192.168.1.10:8000"

endmenu
```

### `firmware/main/app.h`
```c
#pragma once

#include "esp_err.h"

esp_err_t wifi_connect(void);
const char *wifi_ip_str(void);
esp_err_t events_post(const char *json);
void motion_start(void);
void battery_start(void);
esp_err_t camera_http_start(void);
```

### `firmware/main/wifi.c`
```c
#include <stdio.h>
#include <string.h>

#include "app.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"

#define GOT_IP_BIT BIT0

static const char *TAG = "wifi";
static EventGroupHandle_t s_events;
static char s_ip[16] = "";

static void on_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        esp_wifi_connect();
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *e = (ip_event_got_ip_t *)data;
        snprintf(s_ip, sizeof(s_ip), IPSTR, IP2STR(&e->ip_info.ip));
        ESP_LOGI(TAG, "got ip %s", s_ip);
        xEventGroupSetBits(s_events, GOT_IP_BIT);
    }
}

const char *wifi_ip_str(void)
{
    return s_ip;
}

esp_err_t wifi_connect(void)
{
    s_events = xEventGroupCreate();
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_event, NULL));

    wifi_config_t wc = {0};
    strncpy((char *)wc.sta.ssid, CONFIG_CAREBUDDY_WIFI_SSID, sizeof(wc.sta.ssid) - 1);
    strncpy((char *)wc.sta.password, CONFIG_CAREBUDDY_WIFI_PASS, sizeof(wc.sta.password) - 1);
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wc));
    ESP_ERROR_CHECK(esp_wifi_start());

    xEventGroupWaitBits(s_events, GOT_IP_BIT, pdFALSE, pdTRUE, portMAX_DELAY);
    return ESP_OK;
}
```

### `firmware/main/events.c`
```c
#include <stdio.h>
#include <string.h>

#include "app.h"
#include "esp_http_client.h"
#include "esp_log.h"

static const char *TAG = "events";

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
```
### `firmware/main/motion.c`
```c
#include <math.h>
#include <stdio.h>

#include "app.h"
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

#include "app.h"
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
Set `static const char *TAG = "camera_http";`. Add `#include "app.h"`, `#include "bsp/esp_mosaico.h"`, `#include <stdlib.h>`,
`#include "esp_timer.h"`. Then append exactly:
```c
static esp_err_t handle_status(httpd_req_t *req)
{
    char body[96];
    snprintf(body, sizeof(body), "{\"ip\":\"%s\",\"uptime\":%lld}", wifi_ip_str(),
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

### `firmware/main/main.c`
```c
#include <stdio.h>

#include "app.h"
#include "esp_log.h"
#include "nvs_flash.h"

static const char *TAG = "carebuddy";

void app_main(void)
{
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(wifi_connect());
    ESP_ERROR_CHECK(camera_http_start());
    motion_start();
    battery_start();

    char body[96];
    snprintf(body, sizeof(body), "{\"type\":\"hello\",\"ip\":\"%s\"}", wifi_ip_str());
    events_post(body);
    ESP_LOGI(TAG, "CareBuddy running at %s", wifi_ip_str());
}
```

### `firmware/README.md` (max 15 lines)
Needs sibling `../esp-mosaico-vibe`. Steps: `cd firmware && idf.py --preview set-target esp32s31 && idf.py menuconfig`
(CareBuddy menu: Wi-Fi SSID/password, server URL) `&& idf.py build`. Flash/install ONLY via `python mosaico.py`
per `../esp-mosaico-vibe/docs/mosaico-cli.md` (link/symlink `firmware` into `esp-mosaico-vibe/projects/carebuddy`).
Camera board in LEFT slot; console is UART.

**Checkpoint A1 — PUSH** after CMakeLists, partitions, sdkconfig.defaults, main/CMakeLists, idf_component.yml, Kconfig, app.h, wifi.c, events.c: `Add firmware project skeleton, Wi-Fi and event posting`.
**Checkpoint A2 — PUSH** after motion.c, battery.c, camera_http.c, main.c, README.md: `Add firmware motion, battery, camera HTTP and buzz`.
**Build step (after A2, only if** `command -v idf.py` **succeeds and** `echo $IDF_PATH` **is non-empty):**
`cd firmware && idf.py --preview set-target esp32s31 && idf.py build`. If it fails because of an error inside
your own `.c/.h` files, fix that error with the smallest edit, rebuild, and PUSH `Fix firmware build errors`.
If it fails for environment/SDK reasons (idf missing, wrong IDF version, missing component, bsp API mismatch),
do NOT work around it: put the exact first error line in your final message. If `idf.py` is missing, say "not built".

## 6. Execution order

1. Lead: do §2, push.
2. Lead spawns Agents A, B, C **in parallel** with the spawn prompts below.
3. Lead (after all three report): `git pull`, read `git log --stat`, check §2 contracts are consistent
   (`python -c "import ast..."` on all `server/*.py server/flows/*.py`), then report to the user.
4. **User-only Phase 3 (hardware, keys):** fill `server/.env`; `brew install ffmpeg cloudflared`; run server + tunnel;
   `idf.py menuconfig` → build → flash via `python mosaico.py`; open `http://localhost:8000/client.html`; run the
   demo curls in `server/README.md`. This live run is the acceptance gate; nothing here is verified until then.
   Known unverified items to check first: Agora `join` body accepted as-is; `style: openai` custom-LLM works;
   BQ27220 `current_ma` sign; motion threshold `MOVING_JERK_G`.

## 7. Spawn prompts (copy verbatim)

**Agent B:** `You are Agent B (server-core). Repo: /Users/mikhail/Desktop/Projects/Hackathons/physical-ai-hackathon. Read docs/IMPLEMENTATION.md sections 0, 1 and 3 completely, then execute section 3 exactly: create only the files listed there with the exact given content, do the two PUSH checkpoints exactly as section 0 rule 5 says. No tests. No decisions: if anything is unclear, stop and report it.`

**Agent C:** `You are Agent C (flows). Repo: /Users/mikhail/Desktop/Projects/Hackathons/physical-ai-hackathon. Read docs/IMPLEMENTATION.md sections 0, 1, 2 (read-only context) and 4 completely, then execute section 4 exactly: create only the files listed there with the exact given content (README per its outline), do the two PUSH checkpoints exactly as section 0 rule 5 says. No tests. No decisions: if anything is unclear, stop and report it.`

**Agent A:** `You are Agent A (firmware). Repo: /Users/mikhail/Desktop/Projects/Hackathons/physical-ai-hackathon. Read docs/IMPLEMENTATION.md sections 0, 1 and 5 completely, then execute section 5 exactly: create only files under firmware/ with the exact given content (camera_http.c per its copy instructions plus the appended code, ), do the two PUSH checkpoints and the conditional build step exactly as written. Never flash, never install anything. No tests. No decisions: if anything is unclear, stop and report it.`
