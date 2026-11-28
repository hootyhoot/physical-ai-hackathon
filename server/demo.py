import datetime
import time
from dataclasses import asdict
from pathlib import Path

import httpx
from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response

import agora
import device
from config import C, E
from flows import alert, set_pending
from state import S

router = APIRouter()
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "fe" / "dist"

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
    S.morning_last_nag_ts = 0.0
    S.last_motion_ts = now - 3600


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


@router.get("/", response_class=FileResponse)
@router.get("/demo", response_class=FileResponse, include_in_schema=False)
def page():
    index = FRONTEND_DIST / "index.html"
    if not index.is_file():
        return PlainTextResponse("Build CareBuddy from fe/ with npm ci and npm run build.",
                                 status_code=503)
    return FileResponse(index, media_type="text/html")
