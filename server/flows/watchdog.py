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
        if now - S.last_history_poll_ts >= C.history_poll_s:
            S.last_history_poll_ts = now
            if agora.user_texts_since(S.history_base):
                S.last_ok_ts = now
        if S.last_ok_ts > S.watch_ask_ts or S.last_motion_ts > S.watch_ask_ts:
            if S.last_ok_ts > S.watch_ask_ts:
                agora.speak("Thank you. I am glad you are okay.")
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
            S.history_base = agora.history_len()
            set_pending("You just asked the user 'Are you okay?' because the device had not moved for several minutes. "
                        "Reply to their answer with just the word Okay.")
            agora.speak("Are you okay?")
            S.watch_state = "asking"
            S.watch_ask_ts = time.time()
