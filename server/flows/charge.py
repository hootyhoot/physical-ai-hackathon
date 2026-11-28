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
