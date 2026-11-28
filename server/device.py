import httpx

from config import E
from state import S


def _base():
    if S.device_ip:
        return "http://" + S.device_ip
    return E.DEVICE_URL.rstrip("/")


def get_jpg():
    r = httpx.get(_base() + "/jpg", timeout=5)
    r.raise_for_status()
    return r.content


def buzz(ms):
    try:
        httpx.post(_base() + "/buzz?ms=" + str(int(ms)), timeout=3)
    except Exception as e:
        print("buzz failed:", e)
