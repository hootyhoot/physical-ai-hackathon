import agora
import device
from config import C
from flows import alert, has_pain, parse_time, set_pending
from state import S


def _ringing(now):
    if S.last_motion_ts > S.morning_since:
        S.morning = "checkup"
        S.morning_since = now
        S.checkup_history_base = agora.history_len()
        S.checkup_n = 0
        S.checkup_last_ts = now
        set_pending("You just asked the user how they feel this morning and whether they have any pains. "
                    "Listen kindly and reply with one short sentence.")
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


def _alarm_answer(now):
    if now - S.alarm_ask_ts >= C.alarm_wait_timeout_s:
        S.alarm_waiting = False
        set_pending("")
        return
    if now - S.alarm_poll_ts < C.history_poll_s:
        return
    S.alarm_poll_ts = now
    texts = agora.user_texts_since(S.alarm_history_base)
    if not texts:
        return
    t = parse_time(" ".join(texts))
    if t:
        S.alarm_time = t
        S.alarm_fired_date = ""
        S.alarm_waiting = False
        set_pending("")
        agora.speak("Okay, your alarm is set for " + t + ".")
    elif S.alarm_asks < C.alarm_max_asks:
        S.alarm_asks += 1
        S.alarm_history_base = agora.history_len()
        agora.speak("Sorry, I did not catch the time. Please say it like six thirty a m.")
    else:
        S.alarm_waiting = False
        set_pending("")


def _to_carry(now):
    S.morning = "carry"
    S.morning_since = now
    S.morning_last_nag_ts = now
    set_pending("")


def _checkup(now):
    if now - S.checkup_poll_ts >= C.history_poll_s:
        S.checkup_poll_ts = now
        texts = agora.user_texts_since(S.checkup_history_base)
        if len(texts) > S.checkup_n:
            S.checkup_n = len(texts)
            S.checkup_last_ts = now
        if texts and now - S.checkup_last_ts >= C.checkup_settle_s:
            said = " ".join(texts)
            prefix = "⚠️" if has_pain(said) else "\U0001f305"
            alert(prefix + " Morning check-up. They said: \"" + said + "\"", photos=False)
            _to_carry(now)
            return
    if now - S.morning_since >= C.checkup_timeout_s:
        alert("Morning check-up: no answer was received from your parent.", photos=False)
        _to_carry(now)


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
        S.alarm_waiting = True
        S.alarm_asks = 1
        S.alarm_ask_ts = now
        S.alarm_history_base = agora.history_len()
        set_pending("You just asked the user what time they want to wake up tomorrow. "
                    "Reply to their answer with just the word Okay.")
        agora.speak(q)
    if S.alarm_waiting:
        _alarm_answer(now)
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
