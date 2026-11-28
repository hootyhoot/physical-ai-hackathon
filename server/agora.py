import re
import time
import uuid

import httpx
from agora_token_builder import RtcTokenBuilder

from config import C, E
from state import S

_BASE = "https://api.agora.io/api/conversational-ai-agent/v2/projects/" + E.AGORA_APP_ID
_AUTH = (E.AGORA_CUSTOMER_KEY, E.AGORA_CUSTOMER_SECRET)


def _agent_token(channel):
    expire = int(time.time()) + 86400
    return RtcTokenBuilder.buildTokenWithAccount(
        E.AGORA_APP_ID, E.AGORA_APP_CERT, channel, C.agent_uid, 1, expire)


def system_prompt():
    meds = "; ".join(
        s + ": " + ("taken at " + S.meds_taken[s] if s in S.meds_taken else "NOT taken yet")
        for s in C.med_slots)
    pending = ""
    if S.pending_question:
        pending = "What you most recently said to the user without being asked: " + S.pending_question + " "
    return (
        "You are CareBuddy, a warm, patient voice companion for an elderly person living at home. "
        "Speak in one or two short, simple sentences. Never give medical advice or diagnoses; "
        "if the user feels very unwell, say you will let their family know. "
        "Stay on topic: how they feel, their medication, their wake-up alarm, and friendly company. "
        "Politely decline unrelated requests such as news, coding or trivia. "
        "Never speak unless the user speaks to you or you are told exactly what to say. "
        "Never invent reminders, medication times or alarms; only use the facts below. "
        "You cannot set alarms or reminders yourself, so never offer to. "
        "If the user says they took their medication, thank them warmly. "
        "Medication status today: " + meds + ". "
        "Wake-up alarm: " + (S.alarm_time or "not set") + ". "
        + pending +
        "If asked whether they took their medication, answer from the medication status above."
    )


def leave():
    if not S.agent_id:
        return
    try:
        httpx.post(_BASE + "/agents/" + S.agent_id + "/leave", auth=_AUTH, timeout=15)
    except Exception as e:
        print("agora leave failed:", e)
    S.agent_id = ""
    S.channel = ""


def start():
    leave()
    channel = "carebuddy-" + uuid.uuid4().hex[:8]
    body = {
        "name": "carebuddy-" + uuid.uuid4().hex[:8],
        "pipeline_id": E.AGORA_PIPELINE_ID,
        "properties": {
            "channel": channel,
            "token": _agent_token(channel),
            "agent_rtc_uid": C.agent_uid,
            "remote_rtc_uids": [C.device_uid],
            "enable_string_uid": True,
            "idle_timeout": C.agent_idle_timeout_s,
            "interruption": {"enable": False, "disabled_config": {"strategy": "ignore"}},
            "turn_detection": {"config": {"speech_threshold": 0.85, "start_of_speech": {"mode": "vad", "vad_config": {
                "interrupt_duration_ms": 500, "speaking_interrupt_duration_ms": 900, "prefix_padding_ms": 500}},
                "end_of_speech": {"mode": "vad", "vad_config": {"silence_duration_ms": 400}}}},
            "llm": {"system_messages": [{"role": "system", "content": system_prompt()}],
                    "greeting_message": "Hello, I am CareBuddy. I am here with you. How are you today?",
                    "greeting_configs": {"mode": "single_first"},
                    "failure_message": "Sorry, I did not catch that. Could you say it again?"},
            "parameters": {"silence_config": {"timeout_ms": 0}},
        },
    }
    r = httpx.post(_BASE + "/join", json=body, auth=_AUTH, timeout=20)
    if r.status_code != 200:
        print("agora join failed:", r.status_code, r.text)
        raise RuntimeError("agora join failed")
    S.agent_id = r.json()["agent_id"]
    S.channel = channel


def speak(text):
    if not S.agent_id:
        print("speak skipped: no active device session")
        return
    payload = {"text": text.encode("utf-8")[:500].decode("utf-8", "ignore"), "priority": "INTERRUPT"}
    try:
        r = httpx.post(_BASE + "/agents/" + S.agent_id + "/speak",
                       json=payload, auth=_AUTH, timeout=15)
        if r.status_code != 200:
            print("agora speak failed:", r.status_code, r.text)
    except Exception as e:
        print("agora speak error:", e)


def update_prompt():
    if not S.agent_id:
        return
    body = {"properties": {"llm": {"system_messages": [{"role": "system", "content": system_prompt()}]}}}
    try:
        r = httpx.post(_BASE + "/agents/" + S.agent_id + "/update", json=body, auth=_AUTH, timeout=15)
        if r.status_code != 200:
            print("agora update failed:", r.status_code, r.text)
    except Exception as e:
        print("agora update error:", e)


def history():
    if not S.agent_id:
        return []
    try:
        r = httpx.get(_BASE + "/agents/" + S.agent_id + "/history", auth=_AUTH, timeout=15)
        if r.status_code == 200:
            return r.json().get("contents") or []
        print("agora history failed:", r.status_code, r.text)
    except Exception as e:
        print("agora history error:", e)
    return []


def history_len():
    return len(history())


def _words(t):
    return set(re.findall(r"[a-z']+", t.lower()))


def user_texts_since(n):
    hist = history()
    out = []
    recent = [_words(m.get("content", "")) for m in hist[:n] if m.get("role") == "assistant"][-4:]
    for m in hist[n:]:
        text = m.get("content", "")
        if m.get("role") == "assistant":
            recent.append(_words(text))
            recent = recent[-4:]
        elif m.get("role") == "user" and text:
            w = _words(text)
            if w and any(len(w & a) / len(w) >= 0.6 for a in recent):
                continue
            out.append(text)
    return out
