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
    history_base: int = 0
    last_history_poll_ts: float = 0.0
    alarm_waiting: bool = False
    alarm_asks: int = 0
    alarm_ask_ts: float = 0.0
    alarm_history_base: int = 0
    alarm_poll_ts: float = 0.0
    checkup_history_base: int = 0
    checkup_n: int = 0
    checkup_last_ts: float = 0.0
    checkup_poll_ts: float = 0.0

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
    s.alarm_waiting = False
    return s


S = _load()
