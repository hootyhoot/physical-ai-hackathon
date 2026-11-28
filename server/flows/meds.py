import agora
import device
import qr
from config import C
from flows import alert, set_pending
from state import S


def _expire():
    alert("⚠️ Medication for " + S.meds_pending + " was not confirmed within "
          + str(C.med_window_s // 60) + " minutes.", photos=False)
    S.meds_pending = ""
    set_pending("")


def tick(now, dt):
    hm = dt.strftime("%H:%M")
    if hm in C.med_slots and hm not in S.meds_started:
        if S.meds_pending:
            _expire()
        S.meds_started.append(hm)
        S.meds_pending = hm
        S.meds_pending_since = now
        S.meds_last_nag_ts = now
        S.meds_last_scan_ts = 0.0
        set_pending("You just reminded the user to take their " + hm
                    + " medication and to scan the QR code on the medication cabinet.")
        agora.speak("It is time to take your medication. Please scan the code on your medication cabinet.")
        return
    if not S.meds_pending:
        return
    if now - S.meds_pending_since >= C.med_window_s:
        _expire()
        return
    if now - S.meds_last_scan_ts >= C.qr_scan_interval_s:
        S.meds_last_scan_ts = now
        code = None
        try:
            code = qr.scan(device.get_jpg())
        except Exception:
            code = None
        if code and code.startswith(C.qr_prefix):
            slot = S.meds_pending
            S.meds_taken[slot] = dt.strftime("%H:%M")
            S.meds_pending = ""
            set_pending("")
            agora.update_prompt()
            agora.speak("Thank you. I have noted that you took your medication.")
            alert("✅ Medication for " + slot + " taken at " + S.meds_taken[slot] + ".", photos=False)
            return
    if now - S.meds_last_nag_ts >= C.med_nag_s:
        S.meds_last_nag_ts = now
        agora.speak("Please remember to take your medication and scan the code on the cabinet.")
