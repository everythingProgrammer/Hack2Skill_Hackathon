// Shapes of the backend's JSON responses.

export type Health = { status: string; database: string; app: string; java: string; gemini: string }

export type ProjectSummary = {
  id: number
  code: string
  name: string
  source_name: string
  data_date: string | null
  counts: { wbs: number; activities: number; relationships: number }
}

export type WbsNode = {
  id: number
  parent_id: number | null
  code: string
  name: string
  depth: number
  path: string
  activity_count: number
}

export type ActivityRow = {
  id: number
  activity_id: string
  name: string
  wbs_id: number | null
  location: string
  activity_type: string
  status: 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED'
  percent_complete: number
  start: string | null
  finish: string | null
}

export async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url)
  if (!res.ok) throw new Error(`HTTP ${res.status} from ${url}`)
  return (await res.json()) as T
}

export type MatchCandidate = {
  rank: number
  score: number
  name_score: number | null
  location_score: number | null
  meaning_score: number | null
  activity: {
    id: number
    activity_id: string
    name: string
    location: string
    status: string
    percent_complete: number
  }
}

export type ItemMatch = {
  id: number
  band: 'high' | 'medium' | 'low'
  reason: string
  method: string
  candidates: MatchCandidate[]
}

export type ExtractedItem = {
  location: string | null
  activity: string | null
  percent_complete: number | null
  expected_completion: string | null
  source_phrase: string
  match: ItemMatch | null
}

export type Extraction = {
  id: number
  model: string
  status: 'ok' | 'failed'
  error: string | null
  language: string | null
  corrections: string[]
  missing: string[]
  follow_up_question: string | null
  items: ExtractedItem[]
}

export type Report = {
  id: number
  project_id: number | null
  parent_report_id: number | null
  reporter_name: string
  source: string
  text: string
  report_date: string
  created_at: string
  extraction: Extraction | null
}

export async function postJson<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  const data = await res.json()
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `HTTP ${res.status}`)
  return data as T
}
