import { useEffect, useRef, useState } from 'react'
import type { VoiceClip, VoiceInfo } from '../api'

// Phase 7: record a voice report, then let the AI write it down.
// Hold the button to talk (push-to-talk), or tap once to start and again to stop.

const HOLD_MS = 400

function pickMime(): string {
  if (typeof MediaRecorder === 'undefined') return ''
  for (const m of ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']) {
    if (MediaRecorder.isTypeSupported(m)) return m
  }
  return ''
}

export default function VoiceRecorder({
  reporterName,
  projectId,
  onTranscript,
}: {
  reporterName: string
  projectId: number | null
  onTranscript: (clip: VoiceClip) => void
}) {
  const [state, setState] = useState<'idle' | 'recording' | 'sending'>('idle')
  const [seconds, setSeconds] = useState(0)
  const [level, setLevel] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const rec = useRef<MediaRecorder | null>(null)
  const chunks = useRef<Blob[]>([])
  const pressedAt = useRef(0)
  const stopMeter = useRef<() => void>(() => {})

  useEffect(() => {
    if (state !== 'recording') return
    const started = Date.now()
    const t = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 250)
    return () => clearInterval(t)
  }, [state])

  const supported = typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia && pickMime() !== ''

  async function start() {
    setError(null)
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
    } catch {
      setError('Microphone not available. Allow microphone access in the browser and try again.')
      return
    }
    const mime = pickMime()
    const r = new MediaRecorder(stream, { mimeType: mime })
    chunks.current = []
    r.ondataavailable = (e) => e.data.size > 0 && chunks.current.push(e.data)
    r.onstop = () => {
      stream.getTracks().forEach((t) => t.stop())
      stopMeter.current()
      upload(new Blob(chunks.current, { type: mime.split(';')[0] }))
    }
    // A simple input level meter, so the supervisor sees the phone is hearing them.
    try {
      const ctx = new AudioContext()
      const an = ctx.createAnalyser()
      ctx.createMediaStreamSource(stream).connect(an)
      const buf = new Uint8Array(an.fftSize)
      let raf = 0
      const tick = () => {
        an.getByteTimeDomainData(buf)
        let peak = 0
        for (const v of buf) peak = Math.max(peak, Math.abs(v - 128))
        setLevel(peak / 128)
        raf = requestAnimationFrame(tick)
      }
      tick()
      stopMeter.current = () => {
        cancelAnimationFrame(raf)
        ctx.close()
        setLevel(0)
      }
    } catch {
      stopMeter.current = () => {}
    }
    r.start()
    rec.current = r
    setSeconds(0)
    setState('recording')
  }

  function stop() {
    if (rec.current && rec.current.state === 'recording') {
      rec.current.stop()
      setState('sending')
    }
  }

  async function upload(blob: Blob) {
    const form = new FormData()
    form.append('audio', blob, 'report')
    form.append('reporter_name', reporterName)
    if (projectId) form.append('project_id', String(projectId))
    try {
      const res = await fetch('/api/voice/transcribe', { method: 'POST', body: form })
      const data = await res.json()
      if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `HTTP ${res.status}`)
      onTranscript(data as VoiceClip)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setState('idle')
    }
  }

  function down() {
    if (state === 'recording') {
      stop() // second tap stops a tap-started recording
      return
    }
    if (state === 'idle') {
      pressedAt.current = Date.now()
      start()
    }
  }

  function up() {
    // Held down: release to stop. A quick tap keeps recording until the next tap.
    if (state === 'recording' && Date.now() - pressedAt.current > HOLD_MS) stop()
  }

  if (!supported) return <p className="note">Voice recording isn't available in this browser. Type the report instead.</p>

  return (
    <div className="voice">
      <button
        type="button"
        className={`talk ${state}`}
        disabled={state === 'sending'}
        onPointerDown={down}
        onPointerUp={up}
        onContextMenu={(e) => e.preventDefault()}
        data-testid="talk"
      >
        {state === 'recording' ? `● Recording ${seconds}s, release or tap to stop` : state === 'sending' ? 'Listening to the recording…' : '🎤 Hold to talk'}
      </button>
      {state === 'recording' && (
        <span className="meter" aria-hidden>
          <span style={{ width: `${Math.min(100, Math.round(level * 140))}%` }} />
        </span>
      )}
      {error && <span className="bad">{error}</span>}
    </div>
  )
}

// Shown with a voice report: the original recording, and what the AI heard if the
// supervisor changed it before sending.
export function VoiceNote({ voice }: { voice: VoiceInfo | null }) {
  if (!voice) return null
  return (
    <div className="voice-note">
      <span className="tag">🎤 Voice{voice.audio_quality && voice.audio_quality !== 'clear' ? `, ${voice.audio_quality} audio` : ''}</span>
      <audio controls preload="none" src={`/api/voice/clips/${voice.clip_id}/audio`} />
      {voice.edited && (
        <div className="note" dir="auto">
          Corrected by the supervisor. The AI heard: “{voice.transcript}”
        </div>
      )}
    </div>
  )
}
