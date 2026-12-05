// 도구 사용 카드의 값. 전부 Dify 이벤트(도구 노드, 에이전트의 도구 호출)에서 온 것만 쓰고 새 값을 만들지 않는다

export type Call = { id: string; name: string; at: Date; elapsed?: number; done?: boolean; failed?: boolean; input?: [string, string][]; summary?: [string, string][]; raw?: string }

const BAD_STATUS = new Set(['error', 'unsupported', 'no_target'])
const ERROR_TEXT = /tool invoke error|error executing tool/i
// 요약에 먼저 보여 줄 결과 값. 없으면 결과의 앞쪽 값들을 쓴다
const PREFERRED = ['status', 'supported', 'verdict', 'run_id', 'n_selected', 'budget', 'recommended_budget', 'default', 'detail', 'fingerprint', 'ok']
const MAX_RAW = 1500

const short = (v: unknown) => {
  const s = typeof v === 'string' ? v : JSON.stringify(v)
  return s.length > 120 ? `${s.slice(0, 120)}…` : s
}
const isObject = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v)

export function toolInput(v: unknown): [string, string][] {
  if (!isObject(v)) return []
  return Object.entries(v)
    .filter(([k, x]) => k !== 'session_id' && k !== 'since_ts' && x != null && x !== '')
    .map(([k, x]) => [k, short(x)])
}

// 결과는 객체(도구 노드) 또는 "tool response: {...}" 문장(에이전트의 도구 호출)이다
export function toolResult(v: unknown): Pick<Call, 'summary' | 'raw' | 'failed'> {
  let obj: unknown = v
  const text = typeof v === 'string' ? v : v == null ? '' : JSON.stringify(v)
  if (typeof v === 'string') {
    try {
      obj = JSON.parse(v.slice(v.indexOf('{'), v.lastIndexOf('}') + 1))
    } catch {
      obj = null
    }
  }
  const raw = text.length > MAX_RAW ? `${text.slice(0, MAX_RAW)}…` : text
  if (!isObject(obj)) return { summary: text ? [['결과', short(text)]] : [], raw, failed: ERROR_TEXT.test(text) }
  // 추천 도구는 값이 한 단계 안에 있다 (recommend.budget, lookup.status)
  const flat: Record<string, unknown> = { ...obj }
  for (const [outer, inner] of [['recommend', 'budget'], ['recommend', 'reason'], ['lookup', 'status']]) {
    const o = obj[outer]
    if (isObject(o)) flat[`${outer}.${inner}`] = o[inner]
  }
  const scalar = (k: string) => k in flat && flat[k] != null && typeof flat[k] !== 'object'
  let keys = ['recommend.budget', 'recommend.reason', 'lookup.status', ...PREFERRED].filter(scalar)
  if (!keys.length) keys = Object.keys(flat).filter(scalar)
  const failed = (typeof obj.status === 'string' && BAD_STATUS.has(obj.status)) || (typeof v === 'string' && ERROR_TEXT.test(v))
  return { summary: keys.slice(0, 5).map((k) => [k, short(flat[k])]), raw, failed }
}
