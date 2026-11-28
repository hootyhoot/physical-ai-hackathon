import { useEffect, useRef, useState } from "react"
import { createRoot } from "react-dom/client"
import {
  Activity, BatteryMedium, BellRing, Camera, CameraOff, Check,
  ChevronDown, CircleAlert, Clock3, Footprints, HeartPulse, Mic, Pill, Play,
  QrCode, RotateCcw, Send, Settings2, Square, Timer, Vibrate, Volume2, Zap,
} from "lucide-react"
import "@fontsource-variable/dm-sans"
import "@fontsource-variable/space-grotesk"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import medicationQr from "./medication-qr.png"
import "./index.css"

const scenarios = [
  { title: "Medication", icon: Pill, actions: [
    ["meds", "Trigger reminder", BellRing], ["qr", "Simulate QR scan", QrCode],
  ] },
  { title: "Movement", icon: Footprints, actions: [
    ["nomove", "Trigger inactivity check", HeartPulse], ["motion", "Simulate movement", Footprints],
    ["carry", "Trigger forgotten-device reminder", Vibrate],
  ] },
  { title: "Wake-up alarm", icon: BellRing, actions: [
    ["askalarm", "Ask for wake-up time", Clock3], ["ring", "Ring alarm now", BellRing],
  ] },
  { title: "Charging", icon: Zap, actions: [
    ["lowbat", "Simulate low battery", BatteryMedium], ["bedcharge", "Run bedtime charge check", Zap],
  ] },
]

const morningLabels = { idle: "Idle", ringing: "Alarm ringing", checkup: "Morning check-in", carry: "Device reminder" }

function usePolling(path, read) {
  const [result, setResult] = useState({ data: null, state: "loading" })

  useEffect(() => {
    const controller = new AbortController()
    let timer
    let objectUrl

    async function poll() {
      try {
        const response = await fetch(path, {
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]),
          cache: "no-store",
        })
        if (!response.ok) throw new Error(response.statusText)
        const value = await read(response)
        if (controller.signal.aborted) return
        if (objectUrl) URL.revokeObjectURL(objectUrl)
        objectUrl = value instanceof Blob ? URL.createObjectURL(value) : null
        setResult({ data: objectUrl ?? value, state: value === null ? "unavailable" : "ready" })
      } catch {
        if (controller.signal.aborted) return
        setResult(previous => ({ ...previous, state: "unavailable" }))
      }
      timer = window.setTimeout(poll, 3000)
    }

    poll()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [path, read])

  return result
}

const readStatus = response => response.json()
const readCamera = response => response.status === 204 ? null : response.blob()

function actionPath(name) {
  return "/demo/do/" + name
}

function AudioLevel({ id, label, initial, max, unit, disabled, onSet }) {
  const [level, setLevel] = useState(initial)
  const inputRef = useRef(null)

  useEffect(() => {
    const input = inputRef.current
    const apply = () => input.form.requestSubmit()
    input.addEventListener("change", apply)
    return () => input.removeEventListener("change", apply)
  }, [])

  return (
    <form className="volume-form" onSubmit={event => {
      event.preventDefault()
      onSet(inputRef.current.value)
    }}>
      <label htmlFor={id}>{label}</label>
      <input ref={inputRef} id={id} type="range" min="0" max={max} value={level} onChange={event => setLevel(event.target.value)} />
      <output htmlFor={id}>{level}{unit}</output>
      <Button variant="outline" type="submit" disabled={disabled} aria-label={"Set " + label.toLowerCase()}>Set</Button>
    </form>
  )
}

function App() {
  const { data: status, state: connection } = usePolling("/demo/status", readStatus)
  const { data: frame, state: camera } = usePolling("/demo/jpg", readCamera)
  const [busy, setBusy] = useState(false)
  const requestInFlight = useRef(false)
  const [feedback, setFeedback] = useState(null)
  const [speech, setSpeech] = useState("")
  const [alarm, setAlarm] = useState("")

  async function send(path, label, success) {
    if (requestInFlight.current) return
    requestInFlight.current = true
    setBusy(true)
    setFeedback({ text: label + "…", kind: "pending" })
    try {
      const response = await fetch(path, { method: "POST", signal: AbortSignal.timeout(30000) })
      if (!response.ok) throw new Error("HTTP " + response.status)
      const result = await response.json().catch(() => null)
      if (result?.ok === false) throw new Error(result.error || "Request rejected")
      setFeedback({ text: success ?? label + " request sent.", kind: "success" })
    } catch (error) {
      const detail = error.name === "TimeoutError"
        ? "The server took too long to respond."
        : error instanceof TypeError ? "Check the server connection and try again." : error.message + "."
      setFeedback({ text: label + " failed. " + detail, kind: "error" })
    } finally {
      requestInFlight.current = false
      setBusy(false)
    }
  }

  const statusLabel = { loading: "Connecting", ready: "Server connected", unavailable: "Server unreachable" }[connection]
  const cameraLabel = { loading: "Connecting", ready: "Live snapshot", unavailable: frame ? "Last available snapshot" : "Unavailable" }[camera]
  const actionButton = (name, label, Icon, variant = "outline") => (
    <Button key={name} variant={variant} disabled={busy} onClick={() => send(actionPath(name), label)}>
      <Icon aria-hidden="true" />{label}
    </Button>
  )

  return (
    <>
      <header className="site-header">
        <div className="shell header-inner">
          <div className="brand"><span className="brand-mark"><HeartPulse aria-hidden="true" /></span>CareBuddy</div>
          <span className={"connection " + connection} role="status"><i />{statusLabel}</span>
        </div>
      </header>

      <main className="shell">
        <div className="intro">
          <div>
            <h1>Device overview</h1>
            <p>Check your CareBuddy device, manage its voice session, and set the wake-up alarm.</p>
          </div>
        </div>

        <div className="overview">
          <section className="camera-panel" aria-labelledby="camera-title">
            <div className="panel-header">
              <h2 id="camera-title"><Camera aria-hidden="true" />Device camera</h2>
              <span className={"camera-label " + camera}><i />{cameraLabel}</span>
            </div>
            <div className="viewfinder">
              {frame && <img src={frame} alt="Latest snapshot from the CareBuddy device camera" />}
              <div className="viewfinder-border" aria-hidden="true" />
              {!frame && (
                <div className="camera-blank">
                  <span className="camera-lens"><CameraOff aria-hidden="true" /></span>
                  <strong>{camera === "loading" ? "Waiting for a snapshot" : "No camera feed"}</strong>
                  <p>{camera === "loading" ? "Connecting to the device camera." : "Check that your CareBuddy device is online."}</p>
                </div>
              )}
            </div>
            <div className="camera-footer"><span>Device snapshots</span><span>Refreshes every 3 seconds</span></div>
          </section>

          <section className="status-panel" aria-labelledby="status-title">
            <div className="panel-header">
              <h2 id="status-title"><Activity aria-hidden="true" />Device status</h2>
              <span className="device-address">{status?.device_ip || "No device IP"}</span>
            </div>
            <div className="battery">
              <div className="battery-caption"><BatteryMedium aria-hidden="true" />Battery</div>
              <div className="battery-reading"><strong>{status ? status.battery_pct + "%" : "—"}</strong><span>{status ? (status.charging ? "Charging" : "Not charging") : "Awaiting status"}</span></div>
              {status && <meter min="0" max="100" value={status.battery_pct} aria-label="Battery level" />}
            </div>
            <dl className="status-list">
              <div><dt>Motion</dt><dd>{status ? (status.moving ? "Moving" : "Still") : "—"}</dd></div>
              <div><dt>Last motion</dt><dd>{status ? Math.max(0, status.since_motion_s) + " s ago" : "—"}</dd></div>
              <div><dt>Safety check</dt><dd>{status ? (status.watch_state === "asking" ? "Awaiting reply" : "Idle") : "—"}</dd></div>
              <div><dt>Morning routine</dt><dd>{status ? (morningLabels[status.morning] ?? status.morning) : "—"}</dd></div>
              <div><dt>Wake-up alarm</dt><dd>{status ? (status.alarm_waiting ? "Waiting for time" : status.alarm_time || "Not set") : "—"}</dd></div>
            </dl>
            <details className="details">
              <summary>More device details <ChevronDown aria-hidden="true" /></summary>
              <dl className="status-list">
                <div><dt>Agent ID</dt><dd>{status?.agent_id || "—"}</dd></div>
                <div><dt>Pending question</dt><dd>{status?.pending_question || "—"}</dd></div>
                <div><dt>Medication due</dt><dd>{status?.meds_pending || "—"}</dd></div>
                <div><dt>Medication taken</dt><dd>{Object.entries(status?.meds_taken ?? {}).map(([slot, taken]) => slot + " taken at " + taken).join(", ") || "—"}</dd></div>
              </dl>
            </details>
          </section>
        </div>

        <section className="controls" aria-labelledby="controls-title">
          <div className="section-heading">
            <div><h2 id="controls-title">Device controls</h2><p>Manage the voice session, speaker, and alarm.</p></div>
          </div>
          <div className="control-grid">
            <div className="control-cell voice-cell">
              <h3><Mic aria-hidden="true" />Voice session</h3>
              <div className="session-state"><i className={status?.agent_id ? "active" : ""} />{status ? (status.agent_id ? "Session active" : "Session idle") : "Awaiting status"}</div>
              <div className="button-row">
                {actionButton("session", "Start session", Play, "default")}
                {actionButton("stop", "Stop session", Square)}
              </div>
              <AudioLevel id="mic" label="Mic gain" initial="12" max="36" unit=" dB" disabled={busy}
                onSet={db => send("/demo/mic?" + new URLSearchParams({ db }), "Set mic gain", "Mic gain request sent.")} />
            </div>
            <div className="control-cell speaker-cell">
              <form onSubmit={event => {
                event.preventDefault()
                if (speech.trim()) send("/demo/say?" + new URLSearchParams({ text: speech }), "Speak", "Speech request sent.")
              }}>
                <label className="control-label" htmlFor="speech"><Volume2 aria-hidden="true" />Speak through device</label>
                <div className="input-row">
                  <Input id="speech" value={speech} onChange={event => setSpeech(event.target.value)} placeholder="Type a message" required />
                  <Button disabled={busy || !speech.trim()} type="submit"><Send aria-hidden="true" />Speak</Button>
                </div>
              </form>
              <AudioLevel id="volume" label="Volume" initial="100" max="100" unit="%" disabled={busy}
                onSet={v => send("/demo/vol?" + new URLSearchParams({ v }), "Set volume", "Volume request sent.")} />
            </div>
            <form className="control-cell alarm-cell" onSubmit={event => {
              event.preventDefault()
              send("/demo/alarm?" + new URLSearchParams({ time_: alarm }), "Set alarm", "Alarm set for " + alarm + ".")
            }}>
              <label className="control-label" htmlFor="alarm"><Clock3 aria-hidden="true" />Set wake-up time</label>
              <div className="input-row">
                <Input id="alarm" type="time" required value={alarm} onChange={event => setAlarm(event.target.value)} />
                <Button variant="outline" type="submit" disabled={busy}>Set alarm</Button>
              </div>
            </form>
          </div>
        </section>

        <details className="tool-panel">
          <summary><span><QrCode aria-hidden="true" />Medication QR</span><ChevronDown aria-hidden="true" /></summary>
          <div className="operator-content">
            <p>Show this code to the device camera to confirm medication.</p>
            <img className="medication-qr" src={medicationQr} width="300" height="300" alt="Medication confirmation QR code for MED-CABINET" />
          </div>
        </details>

        <details className="tool-panel">
          <summary><span><Settings2 aria-hidden="true" />Operator tools</span><ChevronDown aria-hidden="true" /></summary>
          <div className="operator-content">
            <section aria-labelledby="scenarios-title">
              <div className="section-heading">
                <h2 id="scenarios-title">Scenario testing</h2>
                <p>Simulate events on the connected device. Some scenarios can trigger voice prompts or alerts.</p>
              </div>
              <div className="scenario-grid">
                {scenarios.map(({ title, icon: Icon, actions }) => (
                  <div className="scenario" key={title}>
                    <h3><span className="scenario-icon"><Icon aria-hidden="true" /></span>{title}</h3>
                    <div className="scenario-actions">{actions.map(action => actionButton(...action))}</div>
                  </div>
                ))}
              </div>
            </section>

            <section className="utilities" aria-labelledby="utilities-title">
              <div className="section-heading"><h2 id="utilities-title">Diagnostics</h2></div>
              <div className="utility-bar">
                <div className="timer-info"><Timer aria-hidden="true" /><span>Fast timers</span><strong>{status ? (status.fast_timers ? "On" : "Off") : "—"}</strong></div>
                <div className="button-row">
                  {actionButton("fast_on", "Enable fast timers", Timer)}
                  {actionButton("fast_off", "Disable fast timers", Timer)}
                </div>
                <div className="button-row">
                  {actionButton("alert", "Send test alert", BellRing)}
                  {actionButton("buzz", "Buzz device", Vibrate)}
                  {actionButton("reset", "Reset state", RotateCcw, "destructive")}
                </div>
              </div>
            </section>
          </div>
        </details>
      </main>

      <div className="feedback-region" role="status">
        {feedback && (
          <div className={"feedback " + feedback.kind}>
            {feedback.kind === "error" ? <CircleAlert aria-hidden="true" /> : feedback.kind === "success" ? <Check aria-hidden="true" /> : <Timer aria-hidden="true" />}
            <span>{feedback.text}</span>
            {feedback.kind !== "pending" && <button type="button" onClick={() => setFeedback(null)}>Dismiss</button>}
          </div>
        )}
      </div>
    </>
  )
}

createRoot(document.getElementById("root")).render(<App />)
