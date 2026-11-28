import time

import agora
from state import S

agora.start()
print("agent_id:", S.agent_id, "channel:", S.channel)
time.sleep(3)
agora.speak("Hello, this is a CareBuddy connection test.")
time.sleep(5)
agora.update_prompt()
print("history:", agora.history())
agora.leave()
print("left")
