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
  decision: DecisionBrief | null
}

export type DecisionBrief = {
  decision: 'approve' | 'reject' | 'clarify'
  planner_name: string
  note: string | null
  decided_at: string
  activity_id: string | null
  approved_percent: number | null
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

export type VoiceInfo = { clip_id: number; transcript: string | null; audio_quality: string | null; edited: boolean }

export type VoiceClip = {
  clip_id: number
  status: 'ok' | 'failed'
  error: string | null
  transcript: string | null
  language: string | null
  audio_quality: 'clear' | 'noisy' | 'unusable' | null
  issue: string | null
  rerecord: boolean
  model: string
}

export type Report = {
  id: number
  project_id: number | null
  parent_report_id: number | null
  reporter_name: string
  source: string
  voice: VoiceInfo | null
  text: string
  report_date: string
  created_at: string
  extraction: Extraction | null
}

// ---------------------------------------------------------------- Phase 5: roles and review

export type Role = 'supervisor' | 'planner'
export type DemoUser = { role: Role; name: string; title: string }

// Who is using the page. Sent with every POST; real logins can replace this later.
let identity: { role: Role; name: string } | null = null
export function setIdentity(user: DemoUser | null) {
  identity = user ? { role: user.role, name: user.name } : null
}

export type ReportRef = {
  id: number
  parent_report_id: number | null
  reporter_name: string
  source: string
  voice: VoiceInfo | null
  text: string
  report_date: string
  created_at: string
}

export type ItemValues = {
  location: string | null
  activity: string | null
  percent_complete: number | null
  expected_completion: string | null
  source_phrase: string
}

export type QueueEntry = {
  item_id: number
  report: ReportRef
  item: ItemValues
  follow_up_question: string | null
  match: ItemMatch
}

type ActivityRef = { id: number; activity_id: string; name: string; location: string }

export type DecisionRecord = {
  id: number
  item_id: number
  decision: 'approve' | 'reject' | 'clarify'
  planner_name: string
  decided_at: string
  note: string | null
  report: ReportRef
  item: ItemValues
  proposed: { band: string | null; activity: ActivityRef | null; percent_complete: number | null; expected_finish: string | null }
  approved: { activity: ActivityRef; percent_complete: number; expected_finish: string | null } | null
  original: { percent_complete: number; status: string; start: string | null; finish: string | null } | null
  applied: AppliedBrief | null
}

export type ScheduleValues = {
  percent_complete: number
  status: string
  actual_start: string | null
  actual_finish: string | null
  finish: string | null
}

export type AppliedBrief = { id: number; applied_by: string; applied_at: string; before: ScheduleValues; after: ScheduleValues }

export type AppliedChange = AppliedBrief & {
  decision_id: number
  activity: { id: number; activity_id: string; name: string }
  approved_by: string
  report: ReportRef
}

export type UpdatesSummary = { pending: number; applied: AppliedChange[] }

export type OpenQuestion = {
  decision_id: number
  question: string
  planner_name: string
  asked_at: string
  report: ReportRef
  item: ItemValues
}

export async function postJson<T>(url: string, body: unknown): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (identity) {
    headers['X-SiteSync-Role'] = identity.role
    headers['X-SiteSync-User'] = identity.name
  }
  const res = await fetch(url, {
    method: 'POST',
    headers,
    body: JSON.stringify(body),
  })
  const data = await res.json()
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `HTTP ${res.status}`)
  return data as T
}
