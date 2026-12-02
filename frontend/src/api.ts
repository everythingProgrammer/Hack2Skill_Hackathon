// Shapes of the backend's JSON responses.

export type Health = { status: string; database: string; app: string; java: string }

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
