import time
from dataclasses import asdict

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

import agora
from config import C, E
from demo import FRONTEND_DIST, router as demo_router
from flows import alert, scheduler
from state import S

app = FastAPI()
app.include_router(demo_router)
app.mount(
    "/demo-assets",
    StaticFiles(directory=FRONTEND_DIST / "demo-assets", check_dir=False),
    name="demo-assets",
)


@app.on_event("startup")
def _startup():
    scheduler.start()


@app.post("/event")
def event(body: dict, request: Request):
    t = body.get("type")
    S.device_ip = S.device_ip or request.client.host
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
