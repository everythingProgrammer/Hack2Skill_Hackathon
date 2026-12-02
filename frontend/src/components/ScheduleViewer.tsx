import { useEffect, useState } from 'react'
import { getJson } from '../api'
import type { ActivityRow, ProjectSummary, WbsNode } from '../api'

const STATUS_LABEL: Record<ActivityRow['status'], string> = {
  NOT_STARTED: 'Not started',
  IN_PROGRESS: 'In progress',
  COMPLETED: 'Completed',
}

function formatDate(iso: string | null): string {
  if (!iso) return '–'
  return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

export default function ScheduleViewer({ project }: { project: ProjectSummary }) {
  const [wbs, setWbs] = useState<WbsNode[]>([])
  const [query, setQuery] = useState('')
  const [wbsId, setWbsId] = useState('')
  const [status, setStatus] = useState('')
  const [rows, setRows] = useState<ActivityRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  // Reset filters and load the location list when the project changes.
  useEffect(() => {
    setQuery('')
    setWbsId('')
    setStatus('')
    getJson<WbsNode[]>(`/api/projects/${project.id}/wbs`)
      .then(setWbs)
      .catch(() => setWbs([]))
  }, [project.id])

  // Fetch matching activities, waiting briefly while the user is still typing.
  useEffect(() => {
    const params = new URLSearchParams()
    if (query.trim()) params.set('q', query.trim())
    if (wbsId) params.set('wbs_id', wbsId)
    if (status) params.set('status', status)
    const timer = setTimeout(() => {
      getJson<{ total: number; activities: ActivityRow[] }>(
        `/api/projects/${project.id}/activities?${params}`,
      )
        .then((body) => {
          setRows(body.activities)
          setError(null)
        })
        .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
    }, 200)
    return () => clearTimeout(timer)
  }, [project.id, query, wbsId, status])

  const filtered = query.trim() !== '' || wbsId !== '' || status !== ''

  return (
    <section>
      <div className="filters">
        <label>
          Search
          <input
            id="activity-search"
            type="search"
            placeholder="Activity ID, name or location"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <label>
          Location (WBS)
          <select id="wbs-filter" value={wbsId} onChange={(e) => setWbsId(e.target.value)}>
            <option value="">All locations</option>
            {wbs
              .filter((w) => w.depth > 0 && w.activity_count > 0)
              .map((w) => (
                <option key={w.id} value={w.id}>
                  {'  '.repeat(w.depth - 1)}
                  {w.name} ({w.activity_count})
                </option>
              ))}
          </select>
        </label>
        <label>
          Status
          <select id="status-filter" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Any status</option>
            <option value="NOT_STARTED">Not started</option>
            <option value="IN_PROGRESS">In progress</option>
            <option value="COMPLETED">Completed</option>
          </select>
        </label>
        {filtered && (
          <button
            type="button"
            onClick={() => {
              setQuery('')
              setWbsId('')
              setStatus('')
            }}
          >
            Clear
          </button>
        )}
      </div>

      {error && <p className="bad">Could not load activities: {error}</p>}
      {rows && (
        <p className="note" data-testid="result-count">
          {rows.length} of {project.counts.activities} activities
        </p>
      )}

      {rows && rows.length === 0 && <p>No activities match. Try fewer words or another location.</p>}
      {rows && rows.length > 0 && (
        <div className="scroll table-box">
          <table data-testid="activity-table">
            <thead>
              <tr>
                <th>Activity ID</th>
                <th>Name</th>
                <th>Location</th>
                <th className="num">% done</th>
                <th>Start</th>
                <th>Finish</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((a) => (
                <tr key={a.id}>
                  <td className="mono">{a.activity_id}</td>
                  <td dir="auto">{a.name}</td>
                  <td dir="auto" className="muted">
                    {a.location}
                  </td>
                  <td className="num">
                    <div className="pct">
                      <span style={{ width: `${a.percent_complete}%` }} />
                    </div>
                    {a.percent_complete}%
                  </td>
                  <td className="nowrap">{formatDate(a.start)}</td>
                  <td className="nowrap">{formatDate(a.finish)}</td>
                  <td>
                    <span className={`status ${a.status.toLowerCase()}`}>{STATUS_LABEL[a.status]}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
