import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { getJson, postJson } from '../api'
import type { DecisionBrief, ItemMatch, OpenQuestion, Report, VoiceClip } from '../api'
import VoiceRecorder, { VoiceNote } from './VoiceRecorder'

const EXAMPLES = [
  'Building A ke ground floor pe columns ka kaam 40 percent ho gaya hai, agle Monday tak khatam ho jayega.',
  'Part 1 mein piles ka kaam 50 percent... nahi nahi, 60 percent ho gaya hai.',
  'Excavation work in Part 2 is going on, it will be done by end of the month.',
]

function formatDate(iso: string | null): string {
  if (!iso) return '–'
  return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

const BAND_TEXT = {
  high: 'High: suggested',
  medium: 'Medium: planner picks',
  low: 'Low: needs clarification',
}

function DecisionLine({ d }: { d: DecisionBrief | null }) {
  if (!d) return <p className="note">Waiting for the planner's review.</p>
  if (d.decision === 'approve')
    return (
      <p className="decision-line">
        <span className="decision approve">Approved</span> by {d.planner_name}: {d.activity_id} to {d.approved_percent}%
        (applied to the schedule in the next step)
      </p>
    )
  if (d.decision === 'reject')
    return (
      <p className="decision-line">
        <span className="decision reject">Rejected</span> by {d.planner_name}
        {d.note ? `: ${d.note}` : ''}
      </p>
    )
  return (
    <p className="decision-line">
      <span className="decision clarify">Sent back</span> by {d.planner_name}: “{d.note}”
    </p>
  )
}

function Matches({ match }: { match: ItemMatch | null }) {
  if (!match) return <span className="note">Not matched (no project selected when the report was sent).</span>
  return (
    <div className="matches" data-testid="matches">
      <p className="match-head">
        <span className={`band ${match.band}`}>{BAND_TEXT[match.band]}</span> <span className="note">{match.reason}</span>
      </p>
      {match.candidates.length > 0 && (
        <ol>
          {match.candidates.map((c) => (
            <li key={c.rank} className={c.rank === 1 && match.band === 'high' ? 'suggested' : ''}>
              <span className="mono">{c.activity.activity_id}</span> {c.activity.name}
              <span className="note"> · {c.activity.location || 'no WBS'} · now {c.activity.percent_complete}%</span>
              <span
                className="score"
                title={[
                  c.name_score !== null ? `name ${c.name_score}` : null,
                  c.location_score !== null ? `location ${c.location_score}` : 'no location given',
                  c.meaning_score !== null ? `meaning ${c.meaning_score}` : null,
                ]
                  .filter(Boolean)
                  .join(', ')}
              >
                {Math.round(c.score)}
              </span>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

function ExtractionCard({
  report,
  onAnswer,
  onRetry,
  onRematch,
}: {
  report: Report
  onAnswer: (text: string) => Promise<void>
  onRetry: () => Promise<void>
  onRematch: () => Promise<void>
}) {
  const [answer, setAnswer] = useState('')
  const ex = report.extraction
  if (!ex) return null
  if (ex.status === 'failed')
    return (
      <div className="card" data-testid="extraction">
        <p className="bad">The report was saved, but the AI couldn't read it: {ex.error}</p>
        <button type="button" onClick={onRetry}>
          Try again
        </button>
      </div>
    )
  return (
    <div className="card" data-testid="extraction">
      <p className="note">
        Language: <b>{ex.language}</b> · Report #{report.id}
        {report.parent_report_id ? ` (answer to #${report.parent_report_id})` : ''} · read by {ex.model}
      </p>
      {ex.items.length > 0 && (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Location</th>
                <th>Activity</th>
                <th className="num">% done</th>
                <th>Expected finish</th>
                <th>What was said</th>
              </tr>
            </thead>
            <tbody>
              {ex.items.flatMap((i, n) => [
                <tr key={n} className="item-row">
                  <td>{i.location ?? <span className="missing">not said</span>}</td>
                  <td>{i.activity ?? <span className="missing">not said</span>}</td>
                  <td className="num">
                    {i.percent_complete === null ? <span className="missing">not said</span> : `${i.percent_complete}%`}
                  </td>
                  <td className="nowrap">{formatDate(i.expected_completion)}</td>
                  <td dir="auto" className="muted">
                    “{i.source_phrase}”
                  </td>
                </tr>,
                <tr key={`${n}-m`} className="match-row">
                  <td colSpan={5}>
                    <Matches match={i.match} />
                    {i.match && <DecisionLine d={i.decision} />}
                  </td>
                </tr>,
              ])}
            </tbody>
          </table>
        </div>
      )}
      {ex.items.length > 0 && report.project_id !== null && (
        <p className="note">
          Scores rank the candidates (0 to 100); they are not probabilities. Every match still needs the
          planner's approval before the schedule changes.{' '}
          <button type="button" className="link" onClick={onRematch}>
            Match again
          </button>
        </p>
      )}
      {ex.corrections.length > 0 && (
        <p className="note" data-testid="corrections">
          Corrections heard: {ex.corrections.join('; ')}
        </p>
      )}
      {ex.follow_up_question && !ex.items.some((i) => i.decision?.decision === 'clarify') && (
        <form
          className="follow-up"
          onSubmit={async (e) => {
            e.preventDefault()
            if (!answer.trim()) return
            await onAnswer(answer.trim())
            setAnswer('')
          }}
        >
          <p data-testid="follow-up">
            <b>Question for the supervisor:</b> {ex.follow_up_question}
          </p>
          <input
            id="follow-up-answer"
            value={answer}
            onChange={(e) => setAnswer(e.target.value)}
            placeholder="Type the answer"
          />
          <button type="submit">Send answer</button>
        </form>
      )}
    </div>
  )
}

function PlannerQuestions({
  questions,
  onAnswer,
}: {
  questions: OpenQuestion[]
  onAnswer: (reportId: number, text: string) => Promise<void>
}) {
  const [answers, setAnswers] = useState<Record<number, string>>({})
  if (questions.length === 0) return null
  return (
    <div className="questions" data-testid="planner-questions">
      <h3>Questions from the planner ({questions.length})</h3>
      {questions.map((q) => (
        <form
          key={q.decision_id}
          className="follow-up"
          onSubmit={async (e) => {
            e.preventDefault()
            const text = (answers[q.decision_id] ?? '').trim()
            if (!text) return
            await onAnswer(q.report.id, text)
            setAnswers((a) => ({ ...a, [q.decision_id]: '' }))
          }}
        >
          <p dir="auto">
            On your report “{q.report.text}”, <b>{q.planner_name}</b> asks: <b>{q.question}</b>
          </p>
          <input
            value={answers[q.decision_id] ?? ''}
            onChange={(e) => setAnswers((a) => ({ ...a, [q.decision_id]: e.target.value }))}
            placeholder="Type the answer"
          />
          <button type="submit">Send answer</button>
        </form>
      ))}
    </div>
  )
}

export default function ReportPanel({ projectId, userName }: { projectId: number | null; userName: string }) {
  const [name, setName] = useState(userName)
  const [questions, setQuestions] = useState<OpenQuestion[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [reports, setReports] = useState<Report[]>([])
  const [clip, setClip] = useState<VoiceClip | null>(null)

  function load() {
    const q = projectId ? `?project_id=${projectId}` : ''
    getJson<Report[]>(`/api/reports${q}`)
      .then(setReports)
      .catch(() => setReports([]))
    if (projectId)
      getJson<OpenQuestion[]>(`/api/review/questions?project_id=${projectId}&reporter_name=${encodeURIComponent(name)}`)
        .then(setQuestions)
        .catch(() => setQuestions([]))
    else setQuestions([])
  }
  useEffect(load, [projectId])

  async function act(url: string) {
    setBusy(true)
    setError(null)
    try {
      await postJson<Report>(url, {})
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function send(body: { text: string; parent_report_id?: number; voice_clip_id?: number }) {
    setBusy(true)
    setError(null)
    try {
      await postJson<Report>('/api/reports', { ...body, reporter_name: name, project_id: projectId })
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!text.trim()) return
    const voiceClip = clip && !clip.rerecord ? clip.clip_id : undefined
    await send({ text: text.trim(), voice_clip_id: voiceClip })
    setText('')
    setClip(null)
  }

  function heard(c: VoiceClip) {
    setClip(c)
    if (!c.rerecord && c.transcript) setText(c.transcript)
  }

  return (
    <section className="panel">
      <h2>Progress report</h2>
      <p className="note">
        Type what a supervisor would say, in English, Hindi or Hinglish. The original text is saved as is; the AI
        only reads it, then finds the schedule activities it most likely means. You can also speak: hold the
        microphone button, then check what the AI heard and fix it before sending.
      </p>
      <form onSubmit={submit} className="report-form">
        <label>
          Reported by
          <input id="reporter-name" value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <VoiceRecorder reporterName={name} projectId={projectId} onTranscript={heard} />
        {clip && clip.rerecord && (
          <p className="bad">
            Couldn't hear that clearly{clip.issue ? ` (${clip.issue})` : clip.error ? ` (${clip.error})` : ''}. Please record
            again, closer to the phone or away from the machines.
          </p>
        )}
        {clip && !clip.rerecord && (
          <p className={clip.audio_quality === 'noisy' ? 'warn' : 'note'}>
            {clip.audio_quality === 'noisy'
              ? `Noisy background${clip.issue ? ` (${clip.issue})` : ''}. Please check the text below carefully before sending.`
              : 'Here is what the AI heard. Fix anything that is wrong, then submit.'}
          </p>
        )}
        <textarea
          id="report-text"
          rows={3}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="e.g. Building A ke first floor pe slab ka kaam 60 percent ho gaya, kal tak khatam"
        />
        <div className="examples">
          <span className="note">Try:</span>
          {EXAMPLES.map((ex, n) => (
            <button key={n} type="button" className="link" onClick={() => setText(ex)}>
              Example {n + 1}
            </button>
          ))}
        </div>
        <button type="submit" disabled={busy || !text.trim()}>
          {busy ? 'Reading and matching…' : 'Submit report'}
        </button>
        {error && <p className="bad">{error}</p>}
      </form>

      <PlannerQuestions questions={questions} onAnswer={(id, text) => send({ text, parent_report_id: id })} />

      {reports.length > 0 && <h3>Recent reports</h3>}
      {reports.map((r) => (
        <div key={r.id} className="report">
          <p dir="auto">
            <b>{r.reporter_name}</b> <span className="note">{formatDate(r.created_at)}</span>
            <br />“{r.text}”
          </p>
          <VoiceNote voice={r.voice} />
          <ExtractionCard
            report={r}
            onAnswer={(answer) => send({ text: answer, parent_report_id: r.id })}
            onRetry={() => act(`/api/reports/${r.id}/extract`)}
            onRematch={() => act(`/api/reports/${r.id}/match`)}
          />
        </div>
      ))}
    </section>
  )
}
