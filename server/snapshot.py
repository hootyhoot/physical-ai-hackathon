import subprocess

import device
from config import E


def _rtsp():
    if not E.RTSP_URL:
        return None
    try:
        p = subprocess.run(
            ["ffmpeg", "-y", "-rtsp_transport", "tcp", "-i", E.RTSP_URL,
             "-frames:v", "1", "-q:v", "3", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
            capture_output=True, timeout=10)
        if p.returncode == 0 and p.stdout:
            return p.stdout
    except Exception as e:
        print("rtsp snapshot failed:", e)
    return None


def capture_all():
    out = []
    a = _rtsp()
    if a:
        out.append(a)
    try:
        out.append(device.get_jpg())
    except Exception as e:
        print("device snapshot failed:", e)
    return out
