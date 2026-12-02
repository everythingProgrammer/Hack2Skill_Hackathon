import { useEffect, useState } from 'react'

type Health = { status: string; database: string; app: string }

type CheckState =
  | { kind: 'loading' }
  | { kind: 'ok'; health: Health }
  | { kind: 'error'; message: string }

function App() {
  const [check, setCheck] = useState<CheckState>({ kind: 'loading' })

  useEffect(() => {
    fetch('/api/health')
      .then(async (res) => {
        if (!res.ok) throw new Error(`Backend answered with HTTP ${res.status}`)
        const health = (await res.json()) as Health
        setCheck({ kind: 'ok', health })
      })
      .catch((err: unknown) => {
        const message = err instanceof Error ? err.message : String(err)
        setCheck({ kind: 'error', message })
      })
  }, [])

  return (
    <main style={{ maxWidth: 640, margin: '48px auto', padding: '0 16px' }}>
      <h1>SiteSync AI</h1>
      {check.kind === 'loading' && <p>Checking the backend…</p>}
      {check.kind === 'ok' && (
        <p data-testid="health" style={{ color: '#1d6b3a', fontWeight: 600 }}>
          Backend OK (database: {check.health.database})
        </p>
      )}
      {check.kind === 'error' && (
        <p data-testid="health" style={{ color: '#b3261e', fontWeight: 600 }}>
          Backend not reachable: {check.message}. Is it running on port 8000?
        </p>
      )}
    </main>
  )
}

export default App
