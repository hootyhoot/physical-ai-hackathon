import os
from types import SimpleNamespace
import yaml
from dotenv import load_dotenv

_here = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(_here, ".env"))

with open(os.path.join(_here, "config.yaml")) as _f:
    C = SimpleNamespace(**yaml.safe_load(_f))

_keys = [
    "AGORA_APP_ID", "AGORA_APP_CERT", "AGORA_CUSTOMER_KEY", "AGORA_CUSTOMER_SECRET", "AGORA_PIPELINE_ID",
    "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "RTSP_URL", "DEVICE_URL",
]
E = SimpleNamespace(**{k: os.environ.get(k, "") for k in _keys})
