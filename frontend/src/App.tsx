import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

type Health = { status: string; database: string; app: string; java: string }

type CheckState =
  | { kind: 'loading' }
  | { kind: 'ok'; health: Health }
  | { kind: 'error'; message: string }

type ProjectSummary = {
  id: number
  code: string
  name: string
  source_name: string
  data_date: string | null
  counts: { wbs: number; activities: number; relationships: number }
}

function HealthLine() {
  const [check, setCheck] = useState<CheckState>({ kind: 'loading' })

  useEffect(() => {
    fetch('/api/health')
      .then(async (res) => {
        if (!res.ok) throw new Error(`Backend answered with HTTP ${res.status}`)
        setCheck({ kind: 'ok', health: (await res.json()) as Health })
      })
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
    <p data-testid="health" className={javaOk ? 'good' : 'bad'}>
      Backend OK (database: {check.health.database}, Java for MPXJ: {check.health.java})
    </p>
  )
}

function XerImport({ onImported }: { onImported: () => void }) {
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
      onImported()
    } catch (err) {
      setMessage(`Import failed: ${err instanceof Error ? err.message : String(err)}`)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="panel">
      <h2>Import a Primavera P6 schedule (.xer)</h2>
      <input
        id="xer-file"
        type="file"
        accept=".xer"
        onChange={(e) => setFile(e.target.files?.[0] ?? null)}
      />
      <button type="submit" disabled={!file || busy}>
        {busy ? 'Importing…' : 'Import'}
      </button>
      {message && <p data-testid="import-result">{message}</p>}
    </form>
  )
}

function ProjectList({ refreshKey }: { refreshKey: number }) {
  const [projects, setProjects] = useState<ProjectSummary[]>([])

  useEffect(() => {
    fetch('/api/projects')
      .then((res) => res.json())
      .then((data: ProjectSummary[]) => setProjects(data))
      .catch(() => setProjects([]))
  }, [refreshKey])

  if (projects.length === 0) return <p>No schedules imported yet.</p>
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>Project</th>
            <th>File</th>
            <th>Data date</th>
            <th>Activities</th>
            <th>WBS</th>
            <th>Relationships</th>
          </tr>
        </thead>
        <tbody>
          {projects.map((p) => (
            <tr key={p.id}>
              <td>
                <b>{p.code}</b> {p.name}
              </td>
              <td>{p.source_name}</td>
              <td>{p.data_date?.slice(0, 10) ?? '–'}</td>
              <td>{p.counts.activities}</td>
              <td>{p.counts.wbs}</td>
              <td>{p.counts.relationships}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function App() {
  const [refreshKey, setRefreshKey] = useState(0)
  return (
    <main>
      <h1>SiteSync AI</h1>
      <HealthLine />
      <XerImport onImported={() => setRefreshKey((k) => k + 1)} />
      <h2>Imported schedules</h2>
      <p className="note">
        Schedules come from XER files exported from P6. This is file-based, not a live P6 connection.
      </p>
      <ProjectList refreshKey={refreshKey} />
    </main>
  )
}

export default App
