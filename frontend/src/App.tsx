import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { getJson, setIdentity } from './api'
import type { DemoUser, Health, ProjectSummary } from './api'
import ReportPanel from './components/ReportPanel'
import ReviewQueue from './components/ReviewQueue'
import ScheduleViewer from './components/ScheduleViewer'

type CheckState =
  | { kind: 'loading' }
  | { kind: 'ok'; health: Health }
  | { kind: 'error'; message: string }

function HealthLine() {
  const [check, setCheck] = useState<CheckState>({ kind: 'loading' })

  useEffect(() => {
    getJson<Health>('/api/health')
      .then((health) => setCheck({ kind: 'ok', health }))
      .catch((err: unknown) => {
        setCheck({ kind: 'error', message: err instanceof Error ? err.message : String(err) })
      })
  }, [])

  if (check.kind === 'loading') return <p>Checking the backend…</p>
  if (check.kind === 'error')
    return (
      <p data-testid="health" className="bad">
        Backend not reachable: {check.message}. Is it running on port 8000?
      </p>
    )
  const javaOk = check.health.java === 'ok'
  return (
    <p data-testid="health" className={javaOk ? 'good small' : 'bad'}>
      Backend OK (database: {check.health.database}, Java for MPXJ: {check.health.java}, Gemini:{' '}
      {check.health.gemini})
    </p>
  )
}

function XerImport({ onImported }: { onImported: (p: ProjectSummary) => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!file) return
    setBusy(true)
    setMessage(null)
    const form = new FormData()
    form.append('file', file)
    try {
      const res = await fetch('/api/projects/import-xer', { method: 'POST', body: form })
      const body = await res.json()
      if (!res.ok) throw new Error(body.detail ?? `HTTP ${res.status}`)
      const p = (body as ProjectSummary[])[0]
      setMessage(
        `Imported ${p.code}: ${p.counts.activities} activities, ${p.counts.wbs} WBS nodes, ${p.counts.relationships} relationships.`,
      )
      onImported(p)
    } catch (err) {
      setMessage(`Import failed: ${err instanceof Error ? err.message : String(err)}`)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="import">
      <input id="xer-file" type="file" accept=".xer" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      <button type="submit" disabled={!file || busy}>
        {busy ? 'Importing…' : 'Import .xer'}
      </button>
      {message && (
        <span data-testid="import-result" className="note">
          {message}
        </span>
      )}
    </form>
  )
}

const ROLE_KEY = 'sitesync-role'

function readSavedRole(): string | null {
  // ?as=planner or ?as=supervisor in the address picks the role (handy for screenshots and demos).
  const fromUrl = new URLSearchParams(window.location.search).get('as')
  if (fromUrl) return fromUrl
  try {
    return localStorage.getItem(ROLE_KEY)
  } catch {
    return null
  }
}

function RoleBar({ users, user, onPick }: { users: DemoUser[]; user: DemoUser | null; onPick: (u: DemoUser) => void }) {
  return (
    <div className="role-bar" data-testid="role-bar">
      <span className="note">Using SiteSync as:</span>
      {users.map((u) => (
        <button
          key={u.role}
          type="button"
          className={user?.role === u.role ? 'role on' : 'role'}
          aria-pressed={user?.role === u.role}
          onClick={() => onPick(u)}
        >
          {u.name} <span className="note">({u.title})</span>
        </button>
      ))}
      <span className="note">Demo users, no password. Real logins come later.</span>
    </div>
  )
}

function App() {
  const [users, setUsers] = useState<DemoUser[]>([])
  const [user, setUser] = useState<DemoUser | null>(null)

  useEffect(() => {
    getJson<DemoUser[]>('/api/users')
      .then((list) => {
        setUsers(list)
        const saved = list.find((u) => u.role === readSavedRole()) ?? list[0] ?? null
        setIdentity(saved)
        setUser(saved)
      })
      .catch(() => setUsers([]))
  }, [])

  function pick(u: DemoUser) {
    setIdentity(u)
    setUser(u)
    try {
      localStorage.setItem(ROLE_KEY, u.role)
    } catch {
      /* private window: the choice just isn't remembered */
    }
  }

  const [projects, setProjects] = useState<ProjectSummary[]>([])
  const [selectedId, setSelectedId] = useState<number | null>(null)

  function loadProjects(selectId?: number) {
    getJson<ProjectSummary[]>('/api/projects')
      .then((list) => {
        setProjects(list)
        setSelectedId((current) => selectId ?? current ?? list[0]?.id ?? null)
      })
      .catch(() => setProjects([]))
  }

  useEffect(() => loadProjects(), [])

  const project = projects.find((p) => p.id === selectedId) ?? null

  return (
    <main>
      <header className="top">
        <h1>SiteSync AI</h1>
        <HealthLine />
      </header>
      <RoleBar users={users} user={user} onPick={pick} />

      <div className="panel">
        <h2>Schedule</h2>
        <p className="note">
          Schedules come from .xer files exported from Primavera P6. This is file-based, not a live P6 connection.
        </p>
        <div className="project-row">
          {projects.length > 0 && (
            <select
              id="project-picker"
              value={selectedId ?? ''}
              onChange={(e) => setSelectedId(Number(e.target.value))}
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code}: {p.name} ({p.counts.activities} activities, from {p.source_name})
                </option>
              ))}
            </select>
          )}
          <XerImport onImported={(p) => loadProjects(p.id)} />
        </div>
      </div>

      {user?.role === 'planner' ? (
        <ReviewQueue projectId={project?.id ?? null} />
      ) : user ? (
        <ReportPanel key={user.name} projectId={project?.id ?? null} userName={user.name} />
      ) : null}

      {project ? (
        <ScheduleViewer project={project} />
      ) : (
        <p>No schedules imported yet. Import one of the sample .xer files to begin.</p>
      )}
    </main>
  )
}

export default App
