import datetime
import time
from dataclasses import asdict

import httpx
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse, Response

import agora
import device
from config import C, E
from flows import alert, set_pending
from state import S

router = APIRouter()

_FAST = {"ok_wait_s": 15, "check_interval_s": 20, "alarm_no_motion_alert_s": 25, "carry_nag_s": 12,
         "carry_alert_s": 35, "checkup_settle_s": 6, "med_window_s": 90, "med_nag_s": 20,
         "alarm_ring_interval_s": 12, "alert_cooldown_s": 5}
_ORIG_SLOTS = list(C.med_slots)
_SLOW = {k: getattr(C, k) for k in _FAST}


def _hm():
    return datetime.datetime.now().strftime("%H:%M")


def _ago(now, s):
    return now - s - 1


def _meds():
    hm = _hm()
    if hm not in C.med_slots:
        C.med_slots.append(hm)
    if hm in S.meds_started:
        S.meds_started.remove(hm)
    S.meds_taken.pop(hm, None)


def _qr():
    if not S.meds_pending:
        return
    slot = S.meds_pending
    S.meds_taken[slot] = _hm()
    S.meds_pending = ""
    set_pending("")
    agora.update_prompt()
    agora.speak("Thank you. I have noted that you took your medication.")
    alert("✅ Medication for " + slot + " taken at " + S.meds_taken[slot] + ".", photos=False)


def _nomove():
    now = time.time()
    S.morning = "idle"
    S.watch_state = "idle"
    S.last_motion_ts = _ago(now, C.check_interval_s)
    S.watch_last_check_ts = _ago(now, C.check_interval_s)
    S.last_alert_ts = 0.0


def _alarm_ring():
    now = time.time()
    S.alarm_fired_date = datetime.date.today().strftime("%Y-%m-%d")
    S.morning = "ringing"
    S.morning_since = now
    S.morning_last_ring_ts = 0.0
    S.morning_alerted = False


def _alarm_ask():
    C.bedtime = _hm()
    S.bedtime_date = ""


def _carry():
    now = time.time()
    S.morning = "carry"
    S.morning_since = now
    S.morning_last_nag_ts = now


def _motion():
    S.last_motion_ts = time.time()
    S.moving = True


def _lowbat():
    S.battery_pct = 15
    S.charging = False
    S.last_charge_prompt_ts = 0.0


def _bedcharge():
    S.battery_pct = 30
    S.charging = False
    C.charge_bedtime_check = _hm()
    S.charge_bedtime_date = ""


def _reset():
    now = time.time()
    C.med_slots[:] = [x for x in C.med_slots if x in _ORIG_SLOTS]
    S.meds_started = []
    S.morning = "idle"
    S.watch_state = "idle"
    S.meds_pending = ""
    S.alarm_waiting = False
    S.last_motion_ts = now
    S.watch_last_check_ts = now
    S.battery_pct = 100
    S.charging = False
    set_pending("")


def _fast(on):
    for k, v in (_FAST if on else _SLOW).items():
        setattr(C, k, v)


_ACTIONS = {
    "meds": _meds, "qr": _qr, "nomove": _nomove, "ring": _alarm_ring, "askalarm": _alarm_ask,
    "carry": _carry, "motion": _motion, "lowbat": _lowbat, "bedcharge": _bedcharge, "reset": _reset,
    "fast_on": lambda: _fast(True), "fast_off": lambda: _fast(False),
    "session": agora.start, "stop": agora.leave, "buzz": lambda: device.buzz(800),
    "alert": lambda: alert("Demo alert from CareBuddy.", photos=True),
}


@router.post("/demo/do/{name}")
def do(name: str):
    _ACTIONS[name]()
    return {"ok": True}


@router.post("/demo/say")
def say(text: str):
    agora.speak(text)
    return {"ok": True}


@router.post("/demo/vol")
def vol(v: int):
    base = ("http://" + S.device_ip) if S.device_ip else E.DEVICE_URL.rstrip("/")
    try:
        httpx.post(base + "/vol?v=" + str(v), timeout=5)
    except Exception as e:
        return JSONResponse({"ok": False, "error": "device unreachable: " + type(e).__name__}, status_code=200)
    return {"ok": True}


@router.post("/demo/mic")
def mic(db: int):
    base = ("http://" + S.device_ip) if S.device_ip else E.DEVICE_URL.rstrip("/")
    try:
        httpx.post(base + "/mic?db=" + str(db), timeout=5)
    except Exception as e:
        return JSONResponse({"ok": False, "error": "device unreachable: " + type(e).__name__}, status_code=200)
    return {"ok": True}


@router.post("/demo/alarm")
def alarm(time_: str):
    S.alarm_time = time_
    S.alarm_fired_date = ""
    agora.update_prompt()
    return {"ok": True}


@router.get("/demo/status")
def status():
    d = asdict(S)
    keys = ["device_ip", "moving", "battery_pct", "charging", "agent_id", "watch_state", "morning",
            "meds_pending", "meds_taken", "alarm_time", "alarm_waiting", "pending_question"]
    out = {k: d[k] for k in keys}
    out["since_motion_s"] = int(time.time() - S.last_motion_ts)
    out["fast_timers"] = C.ok_wait_s == _FAST["ok_wait_s"]
    return out


@router.get("/demo/jpg")
def jpg():
    try:
        return Response(device.get_jpg(), media_type="image/jpeg")
    except Exception:
        return Response(status_code=204)


_BTN = [
    ("Session", [("session", "Start voice session"), ("stop", "Stop session")]),
    ("Triggers", [("meds", "Medication reminder now"), ("qr", "Simulate QR scan"),
                  ("nomove", "No movement → Are you okay?"), ("motion", "Simulate movement"),
                  ("askalarm", "Ask wake-up time"), ("ring", "Ring alarm now"),
                  ("carry", "Forgot device nag"), ("lowbat", "Low battery"),
                  ("bedcharge", "Bedtime charge check")]),
    ("Other", [("alert", "Send test alert"), ("buzz", "Buzz device"), ("reset", "Reset state"),
               ("fast_on", "Fast timers ON"), ("fast_off", "Fast timers OFF")]),
]


def _page():
    groups = ""
    for title, items in _BTN:
        groups += "<h2>" + title + "</h2><div class=g>"
        for k, label in items:
            groups += "<button onclick=\"act('" + k + "')\">" + label + "</button>"
        groups += "</div>"
    return """<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>CareBuddy Demo</title><style>
:root{--bg:#f6f7f9;--fg:#1a1d21;--card:#fff;--ac:#2563eb;--mu:#6b7280}
@media(prefers-color-scheme:dark){:root{--bg:#111418;--fg:#e8eaed;--card:#1b1f25;--ac:#60a5fa;--mu:#9aa0a6}}
body{margin:0;padding:16px;background:var(--bg);color:var(--fg);font:15px system-ui,sans-serif;max-width:900px;margin:auto}
h1{font-size:20px}h2{font-size:13px;text-transform:uppercase;color:var(--mu);margin:18px 0 8px}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:8px}
button{padding:12px;border:0;border-radius:10px;background:var(--ac);color:#fff;font-size:15px;cursor:pointer}
button:active{opacity:.7}.card{background:var(--card);border-radius:12px;padding:12px;margin-top:8px}
input{padding:10px;border-radius:8px;border:1px solid var(--mu);background:var(--card);color:var(--fg);font-size:15px}
.row{display:flex;gap:8px;flex-wrap:wrap}.row input{flex:1;min-width:140px}
pre{margin:0;white-space:pre-wrap;font-size:13px}img{max-width:100%;border-radius:10px;margin-top:8px}
#msg{color:var(--mu);font-size:13px;height:18px}
</style></head><body><h1>CareBuddy demo</h1><div id=msg></div>
<h2>Device status</h2><div class=card><pre id=st>…</pre><img id=im></div>
<h2>Speak</h2><div class=row><input id=tx placeholder="Make the agent say…"><button onclick="say()">Say</button></div>
<h2>Medication QR</h2><div class=card style="text-align:center"><div id=qr style="display:inline-block;background:#fff;padding:16px;border-radius:8px"></div>
<div style="color:var(--mu);font-size:13px;margin-top:8px">Show this to the device camera to confirm medication ("MED-CABINET")</div></div>
<h2>Volume</h2><div class=row><input id=vo type=range min=0 max=100 value=100 style="flex:1" onchange="vol()"><button onclick="vol()">Set</button></div>
<h2>Mic gain (dB)</h2><div class=row><input id=mi type=range min=0 max=36 value=12 style="flex:1" onchange="mic()"><button onclick="mic()">Set</button></div>
<h2>Alarm</h2><div class=row><input id=al type=time><button onclick="alarm()">Set alarm</button></div>
""" + groups + """<script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>
<script>
new QRCode(document.getElementById('qr'),{text:'MED-CABINET',width:300,height:300,correctLevel:QRCode.CorrectLevel.M});
const msg=t=>{document.getElementById('msg').textContent=t};
async function post(u){const r=await fetch(u,{method:'POST'});const j=await r.json().catch(()=>({}));msg(r.ok&&j.ok!==false?'done':(j.error||'error '+r.status))}
function act(k){post('/demo/do/'+k)}
function say(){post('/demo/say?text='+encodeURIComponent(document.getElementById('tx').value))}
function vol(){post('/demo/vol?v='+document.getElementById('vo').value)}
function mic(){post('/demo/mic?db='+document.getElementById('mi').value)}
function alarm(){post('/demo/alarm?time_='+document.getElementById('al').value)}
async function tick(){try{const s=await (await fetch('/demo/status')).json();document.getElementById('st').textContent=JSON.stringify(s,null,1)}catch(e){}
document.getElementById('im').src='/demo/jpg?'+Date.now()}
tick();setInterval(tick,3000);
</script></body></html>"""


@router.get("/demo", response_class=HTMLResponse)
def page():
    return _page()
