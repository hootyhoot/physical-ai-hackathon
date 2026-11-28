import re
import time

import agora
import snapshot
import telegram
from config import C
from state import S

_WORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
          "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12"}
_MINUTES = {"thirty": "30", "fifteen": "15", "forty five": "45", "forty-five": "45"}
_PAIN = ["pain", "ache", "aching", "hurt", "sore", "dizzy", "sick", "unwell", "nausea", "chest",
         "breath", "fell", "fall", "headache", "terrible", "not good", "not well", "bad"]


def set_pending(question):
    S.pending_question = question
    S.pending_since = time.time() if question else 0.0
    agora.update_prompt()


def alert(text, photos=True, cooldown=False):
    now = time.time()
    if cooldown and now - S.last_alert_ts < C.alert_cooldown_s:
        return False
    imgs = snapshot.capture_all() if photos else []
    telegram.send_alert(text, imgs)
    S.last_alert_ts = now
    return True


def parse_time(text):
    t = text.lower()
    for w, d in _WORDS.items():
        t = re.sub(r"\b" + w + r"\b", d, t)
    for w, d in _MINUTES.items():
        t = re.sub(r"\b(\d{1,2})\s+" + w + r"\b", lambda m, d=d: m.group(1) + ":" + d, t)
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(a\.?\s?m\.?|p\.?\s?m\.?)?", t)
    if not m:
        return None
    h = int(m.group(1))
    mi = int(m.group(2) or 0)
    ap = (m.group(3) or "").replace(".", "").replace(" ", "")
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    if h > 23 or mi > 59:
        return None
    return "%02d:%02d" % (h, mi)


def has_pain(text):
    t = text.lower()
    return any(w in t for w in _PAIN)
