# CareBuddy firmware

Needs sibling dirs `../esp-mosaico-vibe` and `../esp-webrtc-solution` (commit dc3ab92...). Steps:

1. `cd firmware && idf.py --preview set-target esp32s31 && idf.py menuconfig`
   (CareBuddy menu: App ID, App Cert, WHIP URL, Wi-Fi, server URL), then `idf.py build`.
2. Flash/install ONLY via `python mosaico.py` per `../esp-mosaico-vibe/docs/mosaico-cli.md`
   (link `firmware` into `esp-mosaico-vibe/projects/carebuddy`).

Camera board in LEFT slot; console is UART. The voice session is started by the server
(`/session/start`); no pairing code.
