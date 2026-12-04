import { useEffect, useState } from 'react'
import { getJson, postJson } from '../api'
import { VoiceNote } from './VoiceRecorder'
import type { ActivityRow, DecisionRecord, QueueEntry, ScheduleValues, UpdatesSummary } from '../api'

const BAND_TEXT = { high: 'High: suggested', medium: 'Medium: pick one', low: 'Low: unclear' }

function fmt(iso: string | null | undefined): string {
  if (!iso) return '–'
  return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

function fmtTime(iso: string): string {
  return new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z').toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

type Picked = { id: number; label: string }

function QueueCard({ entry, projectId, onDone }: { entry: QueueEntry; projectId: number; onDone: () => void }) {
  const { match, item, report } = entry
  const top = match.candidates[0]
  const [picked, setPicked] = useState<Picked | null>(
    match.band === 'high' && top ? { id: top.activity.id, label: `${top.activity.activity_id} ${top.activity.name}` } : null,
  )
  const [percent, setPercent] = useState(item.percent_complete === null ? '' : String(item.percent_complete))
  const [finish, setFinish] = useState(item.expected_completion ?? '')
  const [note, setNote] = useState(match.band === 'low' ? entry.follow_up_question ?? '' : '')
  const [search, setSearch] = useState('')
  const [found, setFound] = useState<ActivityRow[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (search.trim().length < 2) {
      setFound([])
      return
    }
    const t = setTimeout(() => {
      getJson<{ activities: ActivityRow[] }>(`/api/projects/${projectId}/activities?q=${encodeURIComponent(search)}`)
        .then((r) => setFound(r.activities.slice(0, 8)))
        .catch(() => setFound([]))
    }, 250)
    return () => clearTimeout(t)
  }, [search, projectId])

  async function decide(decision: 'approve' | 'reject' | 'clarify') {
    setBusy(true)
    setError(null)
    try {
      await postJson(`/api/review/items/${entry.item_id}/decision`, {
        decision,
        activity_id: decision === 'approve' ? picked?.id : undefined,
        percent_complete: decision === 'approve' && percent !== '' ? Number(percent) : undefined,
        expected_finish: decision === 'approve' && finish ? finish : undefined,
        note: note.trim() || undefined,
      })
      onDone()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="review-card" data-testid="queue-item">
      <p dir="auto" className="said">
        <b>{report.reporter_name}</b> <span className="note">report #{report.id}, {fmt(report.created_at)}</span>
        <br />“{report.text}”
      </p>
      <VoiceNote voice={report.voice} />
      <p className="note">
        AI read: <b>{item.activity ?? 'activity not said'}</b> at <b>{item.location ?? 'location not said'}</b>,{' '}
        {item.percent_complete === null ? '% not said' : `${item.percent_complete}%`}
        {item.expected_completion ? `, finish by ${fmt(item.expected_completion)}` : ''}
      </p>
      <p className="match-head">
        <span className={`band ${match.band}`}>{BAND_TEXT[match.band]}</span> <span className="note">{match.reason}</span>
      </p>

      <fieldset className="choices">
        <legend className="note">Activity to update</legend>
        {match.candidates.map((c) => (
          <label key={c.rank}>
            <input
              type="radio"
              name={`pick-${entry.item_id}`}
              checked={picked?.id === c.activity.id}
              onChange={() => setPicked({ id: c.activity.id, label: `${c.activity.activity_id} ${c.activity.name}` })}
            />
            <span className="mono">{c.activity.activity_id}</span> {c.activity.name}
            <span className="note">
              {' '}
              · {c.activity.location} · now {c.activity.percent_complete}%
            </span>
            <span className="score">{Math.round(c.score)}</span>
          </label>
        ))}
        <div className="other">
          <input
            type="search"
            placeholder="Or find another activity (ID, name or location)"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          {found.map((a) => (
            <button
              key={a.id}
              type="button"
              className="link"
              onClick={() => {
                setPicked({ id: a.id, label: `${a.activity_id} ${a.name}` })
                setSearch('')
              }}
            >
              {a.activity_id} {a.name} · {a.location}
            </button>
          ))}
        </div>
        {picked && !match.candidates.some((c) => c.activity.id === picked.id) && (
          <p className="note">
            Picked by hand: <b>{picked.label}</b>
          </p>
        )}
      </fieldset>

      <div className="decide-row">
        <label>
          % complete
          <input type="number" min={0} max={100} value={percent} onChange={(e) => setPercent(e.target.value)} />
        </label>
        <label>
          Expected finish
          <input type="date" value={finish} onChange={(e) => setFinish(e.target.value)} />
        </label>
        <label className="grow">
          Note, or question for the supervisor
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Which part and floor?" />
        </label>
      </div>
      <div className="decide-row">
        <button type="button" className="approve" disabled={busy || !picked} onClick={() => decide('approve')}>
          Approve
        </button>
        <button type="button" disabled={busy} onClick={() => decide('reject')}>
          Reject
        </button>
        <button type="button" disabled={busy || !note.trim()} onClick={() => decide('clarify')}>
          Ask supervisor
        </button>
        {error && <span className="bad">{error}</span>}
      </div>
    </div>
  )
}

const DECISION_TEXT = { approve: 'Approved', reject: 'Rejected', clarify: 'Sent back' }

function status(s: string): string {
  return s.toLowerCase().replace('_', ' ')
}

function Values({ v }: { v: ScheduleValues }) {
  return (
    <>
      {Math.round(v.percent_complete)}%, {status(v.status)}
      <div className="note">
        actual start {fmt(v.actual_start)}
        {v.actual_finish ? ` · actual finish ${fmt(v.actual_finish)}` : ` · finish ${fmt(v.finish)}`}
      </div>
    </>
  )
}

function ScheduleUpdates({ projectId, summary, onApplied }: { projectId: number; summary: UpdatesSummary; onApplied: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function apply() {
    setBusy(true)
    setError(null)
    try {
      await postJson(`/api/review/apply?project_id=${projectId}`, {})
      onApplied()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div data-testid="schedule-updates">
      <div className="decide-row">
        <span>
          <b>{summary.pending}</b> approved update{summary.pending === 1 ? '' : 's'} waiting to be applied
        </span>
        <button type="button" className="approve" disabled={busy || summary.pending === 0} onClick={apply}>
          Apply to schedule
        </button>
        {error && <span className="bad">{error}</span>}
      </div>
      {summary.applied.length > 0 && (
        <div className="scroll">
          <table data-testid="applied">
            <thead>
              <tr>
                <th>Applied</th>
                <th>Activity</th>
                <th>Before</th>
                <th>After</th>
                <th>From report</th>
              </tr>
            </thead>
            <tbody>
              {summary.applied.map((u) => (
                <tr key={u.id}>
                  <td className="nowrap">
                    {fmtTime(u.applied_at)}
                    <div className="note">by {u.applied_by}</div>
                  </td>
                  <td>
                    <span className="mono">{u.activity.activity_id}</span> {u.activity.name}
                  </td>
                  <td className="muted">
                    <Values v={u.before} />
                  </td>
                  <td>
                    <Values v={u.after} />
                  </td>
                  <td dir="auto" className="muted">
                    #{u.report.id} {u.report.reporter_name}: “{u.report.text}”
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="decide-row">
        <span>Download the updated schedule:</span>
        <a className="button" href={`/api/projects/${projectId}/export.xml`} download>
          MSPDI (.xml) for MS Project or P6
        </a>
        <a className="button" href={`/api/projects/${projectId}/export.xer`} download>
          Primavera XER (.xer)
        </a>
      </p>
      <p className="note">
        Exports start from the original XER file and change only the activities applied above. This is a file-based
        exchange: import the file into P6 or Microsoft Project. There is no live P6 connection yet.
      </p>
    </div>
  )
}

function AuditTrail({ rows }: { rows: DecisionRecord[] }) {
  if (rows.length === 0) return <p className="note">No decisions yet.</p>
  return (
    <div className="scroll">
      <table data-testid="audit">
        <thead>
          <tr>
            <th>When</th>
            <th>Decision</th>
            <th>Report (original, kept as is)</th>
            <th>Proposed</th>
            <th>Approved</th>
            <th>Before</th>
            <th>Schedule</th>
            <th>Planner, note</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((d) => (
            <tr key={d.id}>
              <td className="nowrap">{fmtTime(d.decided_at)}</td>
              <td>
                <span className={`decision ${d.decision}`}>{DECISION_TEXT[d.decision]}</span>
              </td>
              <td dir="auto" className="muted">
                #{d.report.id} “{d.report.text}”
              </td>
              <td>
                {d.proposed.activity ? <span className="mono">{d.proposed.activity.activity_id}</span> : '–'}{' '}
                <span className="note">({d.proposed.band})</span>
                <br />
                {d.proposed.percent_complete ?? '–'}% · {fmt(d.proposed.expected_finish)}
              </td>
              <td>
                {d.approved ? (
                  <>
                    <span className="mono">{d.approved.activity.activity_id}</span>
                    <br />
                    {d.approved.percent_complete}% · {fmt(d.approved.expected_finish)}
                  </>
                ) : (
                  '–'
                )}
              </td>
              <td>{d.original ? `${d.original.percent_complete}%, ${status(d.original.status)}` : '–'}</td>
              <td>
                {d.applied ? (
                  <>
                    <span className="decision approve">Applied</span>
                    <div className="note">
                      now {Math.round(d.applied.after.percent_complete)}%, {fmtTime(d.applied.applied_at)}
                    </div>
                  </>
                ) : d.decision === 'approve' ? (
                  <span className="note">waiting to apply</span>
                ) : (
                  <span className="note">no change</span>
                )}
              </td>
              <td>
                {d.planner_name}
                {d.note && <div className="note">{d.note}</div>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function ReviewQueue({ projectId }: { projectId: number | null }) {
  const [queue, setQueue] = useState<QueueEntry[]>([])
  const [trail, setTrail] = useState<DecisionRecord[]>([])
  const [updates, setUpdates] = useState<UpdatesSummary>({ pending: 0, applied: [] })

  function load() {
    if (!projectId) return
    getJson<QueueEntry[]>(`/api/review/queue?project_id=${projectId}`).then(setQueue).catch(() => setQueue([]))
    getJson<DecisionRecord[]>(`/api/review/decisions?project_id=${projectId}`).then(setTrail).catch(() => setTrail([]))
    getJson<UpdatesSummary>(`/api/review/updates?project_id=${projectId}`)
      .then(setUpdates)
      .catch(() => setUpdates({ pending: 0, applied: [] }))
  }
  useEffect(load, [projectId])

  if (!projectId) return <p>Select a schedule first.</p>
  return (
    <section className="panel">
      <h2>Planner review</h2>
      <p className="note">
        Every proposed update waits here, whatever its band. Approving records the decision; nothing in the schedule
        changes until you press <b>Apply to schedule</b>. Rejecting leaves the schedule as it was. Unclear ones can go
        back to the supervisor with a question.
      </p>
      <h3>
        Waiting for you ({queue.length}){' '}
        <button type="button" className="link" onClick={load}>
          Refresh
        </button>
      </h3>
      {queue.length === 0 && <p className="note">Nothing to review.</p>}
      {queue.map((e) => (
        <QueueCard key={e.item_id} entry={e} projectId={projectId} onDone={load} />
      ))}
      <h3>Schedule updates</h3>
      <ScheduleUpdates projectId={projectId} summary={updates} onApplied={load} />
      <h3>Decisions (audit trail)</h3>
      <AuditTrail rows={trail} />
    </section>
  )
}
