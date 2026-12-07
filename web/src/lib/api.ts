// 중계 서버(webapi) 호출과 응답 모양. 개발 중에는 vite가 /api를 127.0.0.1:8900으로 넘긴다

export type Health = {
  dify: { ok: boolean; detail: string }
  tools: { ok: boolean; detail: string }
}

export type Overview = {
  dataset: string
  points: [number, number, 0 | 1][]
  x_edges: number[]
  y_edges: number[]
  selected: { n_demos: number; total_frames: number }
  train: { n_demos: number; total_frames: number }
  composition: Record<string, { worse: number; okay: number; better: number }>
  signals: { name: string; spearman: number; used: boolean }[]
  lengths: Record<'better' | 'okay' | 'worse', { min: number; max: number; mean: number }>
}

export type Judge = {
  diff: number
  ci95: [number, number]
  verdict: string
  n_seeds?: number
  n_pairs?: number
  per_seed_diff?: Record<string, number>
  note?: string
  question?: string
  meaning?: string
  confirmed?: boolean // 하락 기준: 신뢰구간 위쪽 끝이 기준 이내
}

export type TableRow = {
  set: string
  n_demos: number
  n_seeds?: number
  success?: number
  rollouts?: number
  success_rate?: number
  ci95?: [number, number]
  early?: { epoch: number; success: number; rollouts: number; success_rate: number }
  status?: string
}

export type Collect = {
  run_id: string
  fingerprint?: string
  status: string
  label?: string
  config?: { num_epochs: number; early_eval_epoch?: number; rollout_n?: number }
  table?: TableRow[]
  judgement?: Record<string, Judge | string>
  detail?: string
  sets?: Record<string, { n_demos: number; total_frames: number }>
  plan_config?: { num_epochs: number; early_eval_epoch?: number; early_eval_n?: number; rollout_n?: number }
  // 같은 위치끼리 짝지은 재평가가 있으면 (주 판정). judgement 맨 앞의 paired_* 키와 함께 온다
  paired?: { label: string; rates: Record<string, { success: number; rollouts: number; seeds: number }> }
}

export type Paired = {
  label: string
  success: Record<string, string>
  rates: Record<string, { success: number; rollouts: number; seeds: number }>
  gain_vs_random?: Judge
  drop_vs_full?: Judge
  effect_quality?: Judge
  effect_allocation?: Judge
  same_frames?: Judge
}

export type Results = {
  can: Collect & { paired: Paired | null }
  can_budget: Collect
  square: Collect
}

export type RunRow = {
  session_id: string
  start: string
  end: string
  dataset: string | null
  budget: number | null
  review: string | null
  approval: 'approved' | 'rejected' | 'waiting' | null
  selection_run: string | null
  plan: string | null
  n_events: number
}

export type RunEvent = {
  ts: string
  t: number
  tool: string | null
  event: string | null
  duration_sec: number | null
  run_id: string | null
  detail: string | null
}

export type Doc = {
  file: string
  title: string
  source_url: string | null
  doc_type: string | null
  retrieved: string | null
  content?: string
}

export async function getJSON<T>(path: string): Promise<T> {
  const r = await fetch(path)
  if (!r.ok) throw new Error(`${path} ${r.status}`)
  return (await r.json()) as T
}

export async function postJSON<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const j = await r.json()
  if (!r.ok) throw new Error(j?.detail ?? `${path} ${r.status}`)
  return j as T
}

export const postStop = (task_id: string, conversation_id: string) => postJSON<{ ok: boolean }>('/api/stop', { task_id, conversation_id })
export const getHealth = () => getJSON<Health>('/api/health')
// 지원 범위 (접수 점검과 같은 파일)와 올린 파일의 점검 결과
export type Support = { format: string; groups: { key: 'yes' | 'partial' | 'no' | 'unknown'; title: string; rows: { item: string; detail: string }[] }[] }
export type Difference = { label: string; diff: number; ci95: [number, number]; text: string }
export type Resources = { gpu_name: string; gpu_memory_peak_mb: number }
export type Preview = { budget: number; custom: boolean; changed: number; weights: number[] }
export async function postPreview(body: { conversation_id: string; run_id: string; budget: number; weights: string }): Promise<Preview> {
  const r = await fetch('/api/preview', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const j = await r.json()
  if (!r.ok) throw new Error(j?.detail ?? `미리 보기 실패 ${r.status}`)
  return j as Preview
}

// 지난 실험·점검 기록 (curation_tools/history.py). 서버가 gbrain에서 읽어 둔 사본을 돌려준다
export type History = {
  dataset: string
  label: string
  status: 'ok' | 'none'
  rows: { budget: number; date: string | null; curated: number | null; random: number | null; full: number | null; diff: number | null; differs: boolean }[]
  recommend: number | null
  notices: string[]
}
export const getHistory = (dataset: string) => getJSON<History>(`/api/history?dataset=${encodeURIComponent(dataset)}`)

export type Intake = { supported: boolean; problems: { code: string; reason: string; alternative: string }[]; warnings: string[] }
export const getSupport = () => getJSON<Support>('/api/support')
// 진단만 하는 새 형식 (LIBERO, LeRobot)
export type FormatSource = { id: string; format: 'libero' | 'lerobot'; name: string; task: string; n_demos: number | null; error: string | null }
type Spread = { min: number; median: number; max: number }
type Features = { length: number; idle_ratio: number; path_length: number; gripper_switches: number }
export type FormatReport = {
  id: string
  format: 'libero' | 'lerobot'
  name: string
  task: string
  robot?: string
  n_demos: number
  signals: Record<keyof Features, Spread>
  constant_signals: string[]
  duplicate_pairs?: number
  object_start_spread?: Record<string, { x_range_m: number; y_range_m: number }> | null
  excluded_motionless?: string[]
  missing?: string[]
  not_provided: string[]
  notice: string
  reference_order: (Features & { rank: number; id: string })[]
}
export const getFormats = () => getJSON<{ sources: FormatSource[] }>('/api/formats')
export const getFormat = (id: string) => getJSON<FormatReport>(`/api/formats/${encodeURIComponent(id)}`)
export const getOverview = () => getJSON<Overview>('/api/overview')
export const getResults = () => getJSON<Results>('/api/results')
export const getRuns = () => getJSON<{ runs: RunRow[] }>('/api/runs')
export const getRun = (sid: string) => getJSON<{ session_id: string; events: RunEvent[] }>(`/api/runs/${sid}`)
export type CheckResult = { verdict: 'pass' | 'check' | 'no_runs'; numbers?: number; unmatched?: string[]; run_ids?: string[]; detail?: string }
export const postCheck = (sid: string) => postJSON<CheckResult>(`/api/check/${sid}`, {})
export const getDoc =(file: string) => getJSON<Doc>(`/api/docs/${encodeURIComponent(file)}`)


// 학습 결과 판정 (MVP 14). 사용자가 학습 키트로 학습한 결과 파일(results_main·quick·confirm_<지문>.json)을 올리면 판정한다
export type Rate = { set: string; success: number; rollouts: number; rate: number; ci95: [number, number]; seeds?: number[] }
export type Judgement = {
  kind: 'effect' | 'check' | 'quick' | 'confirm'
  title: string
  dataset: string
  budget: number | null
  differences?: Difference[]
  resources?: Resources
  all_selected?: boolean
  epoch: number
  platform?: string | null
  rates: Partial<Record<'curated' | 'random' | 'train', Rate>>
  gain_vs_random?: Judge
  drop_vs_full?: Judge & { confirmed?: boolean }
  missing?: string[]
  note?: string | null
  label?: string
  evidence?: {
    status: string
    same_plan: boolean
    reproduce?: { set: string; seed: number; yours: string; ours: string; same_trials: number; n: number; experiment?: string }[]
    rows: {
      dataset: string
      budget: number
      experiment: string
      rates: Partial<Record<'curated' | 'random' | 'train', Rate>>
      differs?: string
      notice?: string
      previous?: { experiment: string; rates: Partial<Record<'curated' | 'random' | 'train', Rate>>; conditions?: { epoch: number; horizon: number } | null }
    }[]
  }
}
export async function postResult(sid: string, text: string): Promise<Judgement> {
  const r = await fetch(`/api/results/${sid}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: text })
  const j = await r.json()
  if (!r.ok) throw new Error(j?.detail ?? `업로드 실패 ${r.status}`)
  return j as Judgement
}
