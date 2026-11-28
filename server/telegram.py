import json

import httpx

from config import E


def send_alert(text, photos):
    base = "https://api.telegram.org/bot" + E.TELEGRAM_BOT_TOKEN
    try:
        if len(photos) == 0:
            r = httpx.post(base + "/sendMessage",
                           data={"chat_id": E.TELEGRAM_CHAT_ID, "text": text}, timeout=20)
        elif len(photos) == 1:
            r = httpx.post(base + "/sendPhoto",
                           data={"chat_id": E.TELEGRAM_CHAT_ID, "caption": text[:1024]},
                           files={"photo": ("snap.jpg", photos[0], "image/jpeg")}, timeout=30)
        else:
            media = []
            files = {}
            for i, b in enumerate(photos[:2]):
                item = {"type": "photo", "media": "attach://p" + str(i)}
                if i == 0:
                    item["caption"] = text[:1024]
                media.append(item)
                files["p" + str(i)] = ("p" + str(i) + ".jpg", b, "image/jpeg")
            r = httpx.post(base + "/sendMediaGroup",
                           data={"chat_id": E.TELEGRAM_CHAT_ID, "media": json.dumps(media)},
                           files=files, timeout=30)
        if r.status_code != 200:
            print("telegram error:", r.status_code, r.text)
    except Exception as e:
        print("telegram failed:", e)
