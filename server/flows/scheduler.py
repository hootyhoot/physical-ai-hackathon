import datetime
import threading
import time
import traceback

import agora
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
        agora.update_prompt()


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
