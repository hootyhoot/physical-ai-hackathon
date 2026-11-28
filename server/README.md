# CareBuddy server

## 1. Setup
`python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`
`brew install ffmpeg`
`cp .env.example .env` and fill it (App Cert, Customer Key/Secret, Telegram, RTSP, DEVICE_URL).

## 2. Agora connection check (do this first)
`cd server && python smoke_agora.py` — expect `agent_id: ...`, then history output, then `left`.
Any `agora ... failed: <status> <body>` line is the answer to what is wrong.

## 3. Run
`cd server && uvicorn main:app --host 0.0.0.0 --port 8000`
The device starts the voice session itself (`POST /session/start`) when it boots.
Its `SERVER_URL` must be the laptop's LAN address, e.g. `http://192.168.1.10:8000`.

## 4. Fake-device demo curls (use `localhost:8000`)
- hello: `{"type":"hello","ip":"<device ip>"}`
- motion: moving true/false
- battery: `{"type":"battery","pct":15,"charging":false}`
- `POST /debug/speak?text=hello` (needs a live device session)
- `POST /debug/alert?text=test`
- `GET /state`

## 5. Demo shortcuts
Edit `config.yaml` (e.g. `check_interval_s: 20`, `ok_wait_s: 10`, `med_slots` = a time 1-2 minutes ahead), then restart.

## 6. Note
The first photo in an alert is the RTSP camera, the second is the device camera. Either may be missing.

## CareBuddy dashboard

Build the React and shadcn/ui dashboard from the repository root, then start the server using the command above.

```sh
cd fe
npm ci
npm run build
```

Open `http://localhost:8000/`. The previous `/demo` link also opens the dashboard.
Scenario testing and diagnostics are under **Operator tools**.

For frontend development, keep FastAPI running on port 8000 and run `npm run dev` from `fe/`.
Open the URL printed by Vite. Vite serves the frontend and proxies the demo API to FastAPI.
