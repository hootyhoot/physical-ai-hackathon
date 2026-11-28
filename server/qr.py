import cv2
import numpy as np

_det = cv2.QRCodeDetector()


def scan(jpg):
    img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return None
    data, _, _ = _det.detectAndDecode(img)
    return data or None
