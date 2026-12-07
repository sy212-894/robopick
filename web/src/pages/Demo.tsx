import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import Markdown from '../components/Markdown'
import ToolCards from '../components/ToolCards'
import SupportRange from '../components/SupportRange'
import { getDoc, getHistory, postPreview, postStop, type History, type Intake } from '../lib/api'
import { toolInput, toolResult, type Call } from '../lib/tools'
import ResultUpload from '../components/ResultUpload'
import { streamSSE, type DifyEvent } from '../lib/sse'

// 데모: 요청 → Dify 실행(실시간) → 개수 확인 카드(사람) → 선별·검수·학습 키트 → 보고 → 결과 파일 올리기 → 판정.
// 화면의 숫자는 모두 Dify 이벤트(노드 출력)와 도구 결과에서 온다

type Phase = 'idle' | 'running' | 'pending' | 'resuming' | 'done' | 'rejected' | 'stopped' | 'error'

type NodeRow = { id: string; type: string; title: string; done: boolean; elapsed?: number }
type Evidence = {
  file: string
  title: string
  source_url: string | null
  doc_type: string | null
  retrieved: string | null
  score: number | null
  section: string
  chunk: string
}
type Review = {
  run_id: string
  dataset: string
  budget: number
  verdict: string
  issues: Note[]
  warnings: Note[]
  sets: Record<string, { n_demos: number; total_frames: number }>
  train_set: { n_demos: number; total_frames: number }
}
// 진단 정리 노드의 출력: 개수 확인 카드에 보여 줄 진단·추천과 기본 개수
type Diag = { status: string; run_id: string; dataset: string; default_budget: string; diag_md: string; plans?: string; methods_md?: string }
// 선별안 하나. 값은 모두 도구 서버(curation_tools/plans.py)가 만든다
type Plan = { budget: number; label: string; all: boolean; evidence: string; minutes: number }
function parsePlans(s?: string): Plan[] {
  try {
    const v: unknown = JSON.parse(s || '[]')
    return Array.isArray(v) ? (v as Plan[]) : []
  } catch {
    return []
  }
}
type Form = { token: string; runId: string; content: string }
// 검수 알림은 {check, detail} 객체로 온다 (예전 형식은 문자열)
type Note = string | { check?: string; detail?: string }

const PRESETS = [
  { label: 'Can 골라줘 (추천 개수)', q: 'can 데이터로 학습할 시범 골라줘' },
  { label: 'Can 100개', q: 'can 데이터로 학습할 시범 100개 골라줘' },
  { label: 'Square 골라줘', q: 'square 데이터로 학습할 시범 골라줘' },
  { label: 'Can 지난 실험', q: 'can으로 지난 실험 뭐 했어?' },
  { label: '데이터 추천받기', q: '캔을 집어서 통에 옮기는 걸 로봇에게 학습시키고 싶어. 어떤 데이터가 좋아?' },
  { label: '필터 키는 어떻게 써?', q: 'robomimic 필터 키는 어떻게 써?' },
]

// 화면에 단계로 보여줄 노드. 나머지(분기, 정리용 코드 노드)는 숨긴다
const STEP: Record<string, string> = {
  translate: '질문 해석',
  retrieval: '근거 검색',
  agent: '에이전트 판단',
  pend: '진단과 추천',
  confirm: '개수 확인',
  log_ok: '확정 기록',
  sel: '선별',
  review: '검수',
  kit: '학습 키트',
  report: '보고 작성',
}
const MAIN = Object.keys(STEP)
const VISIBLE = new Set(['llm', 'knowledge-retrieval', 'agent', 'tool', 'human-input'])
const TOOL_OF: Record<string, string> = { llm: 'LLM', 'knowledge-retrieval': '지식베이스', 'human-input': '사람' }

// 도구 노드 제목의 괄호 안이 도구 이름이다. 기록 노드만 제목에 이름이 없다
const toolName = (title: string, id?: string) => (id === 'log_ok' ? 'log_event' : /\(([^)]+)\)/.exec(title)?.[1].replace(' ', '.') ?? title)
const clock = (d: Date) => d.toTimeString().slice(0, 8)
const sec = (x?: number) => (x == null ? '' : `${x.toFixed(1)}초`)

const DOT = {
  ok: 'size-2.5 flex-none rounded-full bg-ok shadow-[0_0_0_3px_#fff]',
  wait: 'size-2.5 flex-none rounded-full border-2 border-accent bg-white shadow-[0_0_0_3px_#e8effd]',
  off: 'size-2.5 flex-none rounded-full border border-[#b5bdc7] bg-white shadow-[0_0_0_3px_#fff]',
  stop: 'size-2.5 flex-none rounded-[2px] bg-muted shadow-[0_0_0_3px_#fff]',
}

const card = 'rounded-[10px] border border-line bg-white'
const btnLine = 'h-10 cursor-pointer rounded-md border border-field bg-white px-4 text-sm text-ink'

export default function Demo() {
  // 다른 페이지의 "선별 시작"이 ?q=요청 문장 으로 넘겨줄 수 있다
  const [params] = useSearchParams()
  const [query, setQuery] = useState(params.get('q') || PRESETS[0].q)
  const [phase, setPhase] = useState<Phase>('idle')
  const [error, setError] = useState<string | null>(null)
  const [nodes, setNodes] = useState<NodeRow[]>([])
  const [calls, setCalls] = useState<Call[]>([])
  const [model, setModel] = useState<string | null>(null)
  const [agentText, setAgentText] = useState('')
  const [docs, setDocs] = useState<Evidence[]>([])
  const [review, setReview] = useState<Review | null>(null)
  const [form, setForm] = useState<Form | null>(null)
  const [diag, setDiag] = useState<Diag | null>(null)
  const [action, setAction] = useState<'select' | 'cancel' | null>(null)
  const [chosen, setChosen] = useState('')
  const [reweighted, setReweighted] = useState(false)
  const [convId, setConvId] = useState('')
  const [answer, setAnswer] = useState('')
  const [cost, setCost] = useState<number | null>(null)
  // 경과 시간: 실행 중인 구간만 더한다 (사람이 개수를 정하는 시간은 빼고)
  const [activeMs, setActiveMs] = useState(0)
  const segStart = useRef<number | null>(null)
  const [, tick] = useState(0)
  const abort = useRef<AbortController | null>(null)
  // 중지: 처음 요청의 task_id로 멈춘다. 승인 뒤 다시 받는 지난 상태에는 다른 값이 섞여 있다
  const [taskId, setTaskId] = useState('')
  const [stopping, setStopping] = useState(false)
  const [stopNote, setStopNote] = useState<string | null>(null)
  const stopped = useRef(false)
  const stopTimer = useRef<number | undefined>(undefined)
  // 진행 상자: null이면 상태에 따라 (실행·대기 중 펼침, 끝나면 접음)
  const [openProgress, setOpenProgress] = useState<boolean | null>(null)

  const busy = phase === 'running' || phase === 'resuming'
  useEffect(() => {
    if (!busy) return
    const id = setInterval(() => tick((x) => x + 1), 200)
    return () => clearInterval(id)
  }, [busy])
  useEffect(() => () => abort.current?.abort(), [])
  // 데이터셋 페이지의 "내 데이터 올리기"는 #upload로 온다. 올리기 칸으로 내려간다
  useEffect(() => {
    if (window.location.hash !== '#upload') return
    const id = setTimeout(() => document.getElementById('upload')?.scrollIntoView({ behavior: 'smooth' }), 50)
    return () => clearTimeout(id)
  }, [])

  const elapsed = (activeMs + (segStart.current != null ? Date.now() - segStart.current : 0)) / 1000
  const startSeg = () => (segStart.current = Date.now())
  const endSeg = () => {
    // 값을 먼저 꺼내 둔다. 상태 갱신 함수는 나중에 실행되므로 그 안에서 ref를 읽으면 이미 null이다
    const s = segStart.current
    segStart.current = null
    if (s != null) setActiveMs((m) => m + Date.now() - s)
  }

  function onEvent(e: DifyEvent) {
    // Dify 이벤트의 data는 이벤트·노드 종류마다 모양이 달라 여기서만 any로 읽는다
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const d = (e.data ?? {}) as Record<string, any>
    if (typeof e.conversation_id === 'string' && e.conversation_id) setConvId(e.conversation_id)
    switch (e.event) {
      case 'node_started':
      case 'node_finished': {
        // 진단 정리(코드 노드)는 단계로 보이지 않지만, 출력은 개수 확인 카드에 쓴다
        if (e.event === 'node_finished' && d.node_id === 'diag' && d.outputs) setDiag(d.outputs as Diag)
        if (!VISIBLE.has(d.node_type)) break
        const done = e.event === 'node_finished'
        setNodes((ns) => {
          const row: NodeRow = { id: d.node_id, type: d.node_type, title: d.title, done, elapsed: done ? d.elapsed_time : undefined }
          const k = ns.findIndex((n) => n.id === d.node_id)
          if (k < 0) return [...ns, row]
          // 확인 뒤 다시 받는 지난 상태(snapshot)에는 시작 이벤트가 또 온다. 끝난 기록은 덮지 않는다
          if (!done && ns[k].done) return ns
          const copy = ns.slice()
          copy[k] = { ...row, elapsed: d.node_type === 'human-input' ? undefined : row.elapsed }
          return copy
        })
        if (d.node_type === 'tool') {
          const out = d.outputs?.json?.[0]
          if (done && d.node_id === 'review' && out?.run_id) setReview(out as Review)
          const result = done ? toolResult(out ?? d.error ?? d.outputs?.text) : undefined
          const row: Call = {
            id: d.node_id, name: toolName(d.title, d.node_id), at: new Date(), done,
            elapsed: done ? d.elapsed_time : undefined, input: toolInput(d.inputs), ...result,
            failed: done && (result?.failed || !!d.error || d.status === 'failed' || d.status === 'exception'),
          }
          setCalls((cs) => {
            const k = cs.findIndex((c) => c.id === d.node_id)
            if (k < 0) return [...cs, row]
            if (!done) return cs
            const copy = cs.slice()
            copy[k] = { ...row, at: cs[k].at, input: row.input?.length ? row.input : cs[k].input }
            return copy
          })
        }
        break
      }
      case 'agent_log': {
        const label: string = d.label ?? ''
        if (label.startsWith('CALL ')) {
          const done = d.status !== 'start'
          const out = d.data?.output
          const result = done ? toolResult(out?.tool_response ?? d.error) : undefined
          const patch: Partial<Call> = done
            ? { done, elapsed: d.metadata?.elapsed_time, input: toolInput(out?.tool_call_input), ...result, failed: result?.failed || d.status === 'error' }
            : {}
          setCalls((cs) => {
            const k = cs.findIndex((c) => c.id === d.id)
            if (k < 0) return [...cs, { id: d.id, name: label.slice(5), at: new Date(), ...patch }]
            if (!done) return cs
            const copy = cs.slice()
            copy[k] = { ...copy[k], ...patch }
            return copy
          })
        } else if (label.endsWith(' Thought')) {
          setModel(label.replace(' Thought', '').split('/').pop() ?? null)
          const o = d.data?.output
          if (d.status === 'success' && typeof o === 'string' && o.trim()) setAgentText(o)
        }
        break
      }
      case 'evidence':
        setDocs(e.docs as Evidence[])
        break
      case 'human_input_required':
        setForm({ token: d.form_token, runId: String(e.workflow_run_id ?? ''), content: d.form_content })
        break
      case 'workflow_paused':
        setForm((f) => (f ? { ...f, runId: d.workflow_run_id ?? f.runId } : f))
        break
      case 'message':
        setAnswer((a) => a + String(e.answer ?? ''))
        break
      case 'message_replace':
        setAnswer(String(e.answer ?? ''))
        break
      case 'message_end': {
        const u = (e.metadata as { usage?: { total_price?: string | number } } | undefined)?.usage
        if (u?.total_price) setCost(Number(u.total_price))
        break
      }
      case 'final_message':
        if (typeof e.answer === 'string') setAnswer(e.answer)
        break
      case 'error':
        setError(String(e.message ?? '실행 중 오류'))
        break
    }
  }

  function reset() {
    abort.current?.abort()
    setPhase('idle')
    setError(null)
    setNodes([])
    setCalls([])
    setModel(null)
    setAgentText('')
    setDocs([])
    setReview(null)
    setForm(null)
    setDiag(null)
    setAction(null)
    setChosen('')
    setConvId('')
    setAnswer('')
    setCost(null)
    setActiveMs(0)
    segStart.current = null
    setTaskId('')
    setStopping(false)
    setStopNote(null)
    stopped.current = false
    window.clearTimeout(stopTimer.current)
    setOpenProgress(null)
  }

  async function stop() {
    if (!taskId || !convId || stopping) return
    setStopping(true)
    setStopNote(null)
    stopped.current = true
    const ac = abort.current
    try {
      await postStop(taskId, convId)
    } catch (err) {
      setStopNote((err as Error).message)
    }
    // 멈추면 흐름이 스스로 끝난다. 끝 신호가 오지 않으면 화면에서 연결을 끊는다
    stopTimer.current = window.setTimeout(() => {
      if (abort.current !== ac) return
      ac?.abort()
      endSeg()
      setPhase('stopped')
    }, 15000)
  }

  function finish(next: Phase) {
    window.clearTimeout(stopTimer.current)
    setOpenProgress(null)
    setPhase(stopped.current ? 'stopped' : next)
  }

  async function send(q = query) {
    if (!q.trim() || busy) return
    reset()
    setQuery(q)
    setPhase('running')
    startSeg()
    const ac = new AbortController()
    abort.current = ac
    let paused = false
    try {
      await streamSSE('/api/chat', { query: q }, (e) => {
        if (e.event === 'workflow_paused') paused = true
        if (typeof e.task_id === 'string' && e.task_id) setTaskId((t) => t || (e.task_id as string))
        onEvent(e)
      }, ac.signal)
      finish(paused ? 'pending' : 'done')
    } catch (err) {
      if (ac.signal.aborted) return
      if (!stopped.current) setError((err as Error).message)
      finish('error')
    } finally {
      endSeg()
    }
  }

  async function decide(act: 'select' | 'cancel', budget: string, weights: string) {
    if (!form) return
    setAction(act)
    setChosen(budget)
    setReweighted(isCustom(weights))
    setPhase('resuming')
    startSeg()
    const ac = new AbortController()
    abort.current = ac
    try {
      // 카드의 입력칸 값(고를 개수)을 Dify 양식 입력으로 넘긴다
      await streamSSE('/api/approve', { form_token: form.token, action: act, workflow_run_id: form.runId, conversation_id: convId, inputs: { budget, weights } }, onEvent, ac.signal)
      finish(act === 'select' ? 'done' : 'rejected')
    } catch (err) {
      if (ac.signal.aborted) return
      if (!stopped.current) setError((err as Error).message)
      finish('error')
    } finally {
      endSeg()
    }
  }

  // 진행 단계: 받은 노드 + 아직 오지 않은 주요 단계(회색)
  const seen = new Set(nodes.map((n) => n.id))
  const lastMain = Math.max(-1, ...nodes.map((n) => MAIN.indexOf(n.id)))
  const upcoming = busy || phase === 'pending' ? MAIN.slice(lastMain + 1).filter((id) => !seen.has(id)) : []
  const agentCalls = calls.filter((c) => !nodes.some((n) => n.id === c.id))
  const ended = phase === 'done' || phase === 'rejected' || phase === 'stopped' || phase === 'error'
  const showProgress = openProgress ?? !ended

  const status: Record<Phase, [string, string]> = {
    idle: ['요청 전', 'text-sub'],
    running: ['실행 중', 'text-accent'],
    pending: ['개수 확인 대기', 'text-accent'],
    resuming: [action === 'cancel' ? '취소 처리 중' : '선별·검수·학습 키트 만드는 중', 'text-accent'],
    done: ['완료', 'text-ok'],
    rejected: ['취소됨', 'text-sub'],
    stopped: ['중지함', 'text-sub'],
    error: ['오류', 'text-danger'],
  }

  return (
    <main className="bg-paper">
      <div className="mx-auto max-w-[1280px] px-8 pt-8 pb-16">
        <div className="dot-grid mb-6 rounded-[10px] border border-line bg-white px-7 pt-7 pb-6">
          <h1 className="m-0 text-[28px] font-bold tracking-tight">선별하기</h1>
          <p className="mt-1.5 text-[15px] text-[#475060]">
            공개 데이터를 고르거나 내 데이터를 올려 요청하세요. 데이터를 분석해 위치 편중·중복을 진단하고, 실험으로 확인된 개수를 추천합니다. 사람이 개수를 확정하면 학습 전에 좋은 시범을 골라 바로 돌릴 수 있는 학습 키트를 줍니다. 학습은 자기 환경에서 하고, 결과 파일을 올리면 판정합니다.
          </p>
        </div>

        {phase === 'idle' && <SupportRange />}

        <div className="flex flex-wrap items-start gap-6">
          <div className="flex min-w-0 flex-[999_1_640px] flex-col gap-4">
            <section className={`${card} p-5`}>
              <label htmlFor="req" className="mb-2 block text-[13px] text-[#475060]">
                요청
              </label>
              <form
                className="flex flex-wrap gap-2"
                onSubmit={(e) => {
                  e.preventDefault()
                  send()
                }}
              >
                <input
                  id="req"
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  disabled={busy}
                  className="h-[46px] min-w-0 flex-[1_1_320px] rounded-md border border-field bg-white px-3.5 text-[15px] text-ink disabled:bg-paper"
                />
                <button
                  type="submit"
                  disabled={busy || !query.trim()}
                  className="h-[46px] cursor-pointer rounded-md bg-ink px-5 text-[15px] font-medium text-white disabled:cursor-wait disabled:opacity-60"
                >
                  {busy ? '실행 중' : '보내기'}
                </button>
              </form>
              <div className="mt-3 flex flex-wrap gap-2">
                {PRESETS.map((p) => (
                  <button
                    key={p.label}
                    type="button"
                    disabled={busy}
                    onClick={() => send(p.q)}
                    className="h-8 cursor-pointer rounded-2xl border border-[#d5dae0] bg-white px-3 text-[13px] text-body disabled:cursor-wait disabled:opacity-60"
                  >
                    {p.label}
                  </button>
                ))}
              </div>
              <DataUpload disabled={busy} onUploaded={(name) => setQuery(`내 파일 ${name}에서 학습할 시범 골라줘`)} />
            </section>

            {error && (
              <section role="alert" className="rounded-[10px] border border-[#e8b4ad] bg-white p-5 text-sm text-danger">
                {error}
                <button type="button" onClick={reset} className={`${btnLine} ml-3`}>
                  처음으로
                </button>
              </section>
            )}

            {/* 사람이 할 일은 진행 과정·도구 카드보다 위에 둔다. 아래에 두면 화면 몇 개를 내려야 보였다 */}
            {form && phase === 'pending' && <Confirm diag={diag} form={form} sid={convId} onDecide={decide} />}

            {phase !== 'idle' && (
              <section className={`${card} p-5`}>
                <div className="mb-3.5 flex items-baseline justify-between">
                  <h2 className="m-0 text-[15px] font-semibold">진행</h2>
                  <span className="flex items-center gap-3">
                    <span className="font-mono text-xs text-sub">
                      {busy ? `${elapsed.toFixed(1)}초 경과` : `총 ${elapsed.toFixed(1)}초${form ? ' (개수 확인 대기 제외)' : ''}`}
                    </span>
                    {busy && action !== 'cancel' && (
                      <button type="button" onClick={stop} disabled={!taskId || !convId || stopping} className={`${btnLine} !h-8 disabled:cursor-wait disabled:opacity-60`}>
                        {stopping ? '중지하는 중' : '중지'}
                      </button>
                    )}
                    {ended && (
                      <button type="button" aria-expanded={showProgress} onClick={() => setOpenProgress(!showProgress)} className={`${btnLine} !h-8`}>
                        {showProgress ? '접기' : '펼치기'}
                      </button>
                    )}
                  </span>
                </div>
                {stopping && busy && <p role="status" className="mt-0 mb-2 text-[13px] text-sub">이미 시작한 단계 하나는 끝날 수 있습니다. 새 선별과 키트는 시작하지 않습니다.</p>}
                {!showProgress && (
                  <p className="m-0 text-[13px] text-[#475060]">
                    {status[phase][0]} · 단계 {nodes.length}개 · 도구 {calls.length}회{calls.some((c) => c.failed) ? ` (실패 ${calls.filter((c) => c.failed).length}회)` : ''} · {elapsed.toFixed(1)}초
                  </p>
                )}
                <div hidden={!showProgress}>
                <ol className="relative m-0 flex list-none flex-col p-0">
                  <div className="absolute top-5 bottom-5 left-1 w-0.5 bg-line" />
                  {nodes.map((n) => {
                    const human = n.type === 'human-input'
                    const waiting = human && !n.done
                    const name = human ? (waiting ? '개수 확인 대기' : action === 'cancel' ? '개수 확인 취소' : `개수 확정 ${chosen}개${reweighted ? ' · 가중치 변경' : ''}`) : STEP[n.id] ?? n.title
                    const cut = ended && !n.done
                    const dot = cut ? DOT.stop : waiting || !n.done ? DOT.wait : human && action === 'cancel' ? DOT.stop : DOT.ok
                    const tool = TOOL_OF[n.type] ?? (n.type === 'agent' ? `${model ?? 'LLM'} · 도구 ${agentCalls.length}회` : toolName(n.title, n.id))
                    return (
                      <li key={n.id}>
                        <div className="relative flex items-center gap-3.5 py-2.5">
                          <span className={dot} />
                          <span className={`flex-1 text-sm ${!n.done ? 'text-accent' : 'text-ink'}`}>{name}</span>
                          <span className="font-mono text-xs text-sub">{tool}</span>
                          <span className="w-16 text-right font-mono text-xs text-body">{cut ? '끝나지 않음' : waiting ? '대기 중' : n.done ? sec(n.elapsed) : '진행 중'}</span>
                        </div>
                        {n.type === 'agent' && agentCalls.length > 0 && (
                          <ul className="m-0 mb-1 ml-6 flex list-none flex-col gap-1 p-0">
                            {agentCalls.map((c) => (
                              <li key={c.id} className="flex items-center gap-3 font-mono text-xs text-body">
                                <span className="text-muted">└</span>
                                <span className="flex-1">{c.name}</span>
                                <span className="w-16 text-right">{c.elapsed != null ? sec(c.elapsed) : '진행 중'}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                      </li>
                    )
                  })}
                  {upcoming.map((id) => (
                    <li key={id} className="relative flex items-center gap-3.5 py-2.5">
                      <span className={DOT.off} />
                      <span className="flex-1 text-sm text-muted">{STEP[id]}</span>
                    </li>
                  ))}
                </ol>
                <ToolCards calls={calls} ended={ended} />
                </div>
              </section>
            )}

            {phase === 'stopped' && (
              <section className={`${card} p-6`}>
                <h2 className="m-0 text-lg font-semibold">중지함</h2>
                <p className="mt-2 text-sm text-[#475060]">
                  실행을 중지했습니다. 중지를 누르기 전에 시작한 단계 하나는 끝났을 수 있고, 그 뒤에는 새 선별과 학습 키트를 만들지 않습니다. 실제로 무엇이 실행됐는지는 실행 기록에서 확인합니다.
                </p>
                {stopNote && <p role="alert" className="mt-2 mb-0 text-sm text-danger">{stopNote}</p>}
                <div className="mt-4 flex flex-wrap items-center gap-3">
                  <button type="button" onClick={reset} className={btnLine}>
                    새 요청
                  </button>
                  <Link to={`/runs?sid=${convId}`} className="text-[13px]">
                    이 대화의 기록 보기
                  </Link>
                </div>
              </section>
            )}

            {agentText && phase !== 'done' && phase !== 'rejected' && phase !== 'stopped' && (
              <section className={`${card} p-6`}>
                <h2 className="m-0 mb-2 text-[15px] font-semibold">에이전트 답변</h2>
                {form && <p className="mt-0 mb-3 text-[13px] text-sub">개수를 확정하기 전의 답변입니다. 여기의 추천 개수와 근거는 기본 가중치 기준입니다.</p>}
                <Markdown text={agentText} />
              </section>
            )}

            {phase === 'rejected' && (
              <section className={`${card} p-6`}>
                <h2 className="m-0 text-lg font-semibold">고르지 않음</h2>
                <p className="mt-2 text-sm text-[#475060]">개수 확인을 취소해 시범을 고르지 않았습니다. 개수나 데이터를 바꿔 다시 요청할 수 있습니다.</p>
                {answer && (
                  <div className="mt-4 border-t border-line-soft pt-4">
                    <Markdown text={answer} />
                  </div>
                )}
                <button type="button" onClick={reset} className={`${btnLine} mt-4`}>
                  새 요청
                </button>
              </section>
            )}

            {phase === 'done' && <Report answer={answer} chosen={action === 'select' ? chosen : null} reweighted={reweighted} sid={convId} onReset={reset} />}
          </div>

          <aside className="flex min-w-0 flex-[1_1_300px] flex-col gap-4">
            <section className={`${card} p-5`}>
              <h2 className="m-0 mb-3.5 text-[15px] font-semibold">실행 정보</h2>
              <dl className="m-0 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-2.5 text-[13px]">
                <dt className="text-sub">상태</dt>
                <dd className={`m-0 font-medium ${status[phase][1]}`}>{status[phase][0]}</dd>
                <dt className="text-sub">실행 ID</dt>
                <dd className="m-0 font-mono text-xs [overflow-wrap:anywhere]">{review?.run_id ?? diag?.run_id ?? '-'}</dd>
                <dt className="text-sub">대화 ID</dt>
                <dd className="m-0 font-mono text-xs">{convId ? convId.slice(0, 8) : '-'}</dd>
                <dt className="text-sub">데이터</dt>
                <dd className="m-0">{review ? `${review.dataset} · 선별 후보 ${review.train_set.n_demos}개` : diag?.dataset || '-'}</dd>
                <dt className="text-sub">모델</dt>
                <dd className="m-0">{model ?? '-'}</dd>
                <dt className="text-sub">응답 시간</dt>
                <dd className="m-0 font-mono text-xs">{phase === 'idle' ? '-' : `${elapsed.toFixed(1)}s`}</dd>
                <dt className="text-sub">비용</dt>
                <dd className="m-0 font-mono text-xs">{cost != null ? `$${cost.toFixed(4)}` : busy || phase === 'pending' ? '집계 중' : '-'}</dd>
              </dl>
            </section>

            <section className={`${card} p-5`}>
              <h2 className="m-0 mb-3 text-[15px] font-semibold">도구 호출 기록</h2>
              {calls.length === 0 ? (
                <p className="m-0 text-xs text-sub">아직 호출이 없습니다.</p>
              ) : (
                <ol className="m-0 flex list-none flex-col gap-2 p-0 font-mono text-xs">
                  {calls.map((c) => (
                    <li key={c.id} className="flex gap-2.5">
                      <span className="text-muted">{clock(c.at)}</span>
                      <span className="flex-1 text-[#22282f]">{c.name}</span>
                      <span className="text-sub">{c.elapsed != null ? `${c.elapsed.toFixed(2)}s` : ''}</span>
                    </li>
                  ))}
                </ol>
              )}
              <Link to={convId ? `/runs?sid=${convId}` : '/runs'} className="mt-3.5 inline-block text-[13px]">
                {convId ? '이 대화의 전체 기록 보기' : '전체 기록 보기'}
              </Link>
            </section>

            <EvidencePanel docs={docs} />
          </aside>
        </div>
      </div>
    </main>
  )
}

// ---------- 개수 확인 카드 (사람 확인): 진단·추천·근거를 보고 고를 개수를 확정한다 ----------

// 품질 신호 가중치. 순서와 범위(0~3)는 도구 서버(curation_tools/select_demos.py)와 같다
const SIGNALS = ['길이', '정지 비율', '이동 거리', '그리퍼 개폐']
const isCustom = (weights: string) => new Set(weights.split(',')).size > 1

function Confirm({ diag, form, sid, onDecide }: {
  diag: Diag | null
  form: Form
  sid: string
  onDecide: (a: 'select' | 'cancel', budget: string, weights: string) => void
}) {
  const [value, setValue] = useState(diag?.default_budget ?? '')
  const box = useRef<HTMLElement>(null)
  // 카드가 아래 진행 과정 위에 끼어들면 브라우저가 보던 곳을 유지하려고 아래로 밀어 버려서, 그려진 뒤에 카드 처음으로 옮긴다
  useEffect(() => {
    const t = setTimeout(() => box.current?.scrollIntoView({ block: 'start' }), 150)
    return () => clearTimeout(t)
  }, [])
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => setValue(diag?.default_budget ?? ''), [diag?.default_budget])
  // 진단이 없으면(이벤트를 놓친 경우) Dify 양식 본문을 그대로 보여 준다. 입력칸 자리 표시는 지운다
  const body = diag?.diag_md || form.content.replace(/\{\{#\$output\.\w+#\}\}/g, '').replace(/^## .*\n/, '')
  const plans = parsePlans(diag?.plans)
  const all = plans.find((p) => p.all)
  const isAll = !!all && Number(value) === all.budget
  const [w, setW] = useState([1, 1, 1, 1])
  const weights = w.join(',')
  const zero = w.every((x) => x === 0)
  const custom = !zero && !isAll && isCustom(weights)
  const [seen, setSeen] = useState<{ key: string; text: string } | null>(null)
  const key = `${value}|${weights}`
  const runId = diag?.run_id
  useEffect(() => {
    const n = Number(value)
    if (!custom || !runId || !Number.isInteger(n) || n < 10) return
    const t = setTimeout(() => {
      postPreview({ conversation_id: sid, run_id: runId, budget: n, weights })
        .then((p) => setSeen({ key, text: `기본 가중치로 고를 때와 비교해 ${p.changed}개가 바뀝니다` }))
        .catch((e) => setSeen({ key, text: (e as Error).message }))
    }, 500)
    return () => clearTimeout(t)
  }, [custom, runId, sid, value, weights, key])
  // 가중치를 바꾸면 추천 개수와 실험 근거(기본 가중치의 것)는 이번 선별에 해당하지 않는다
  const shownBody = custom
    ? body
        .split('\n')
        .filter((l) => !l.includes('추천 개수') && !l.includes('학습 실험으로'))
        .join('\n')
    : body
  const submit = () => {
    const n = Number(value)
    if (!Number.isInteger(n) || n < 10 || (all && n > all.budget)) {
      setErr(all ? `10부터 ${all.budget} 사이의 정수를 넣어 주세요` : '10 이상의 정수를 넣어 주세요')
      return
    }
    if (zero && !isAll) {
      setErr('가중치를 모두 0으로 둘 수 없습니다')
      return
    }
    setErr(null)
    // 전체를 쓰면 가중치는 결과에 영향이 없으므로 기본값으로 보낸다 (진행 표시와 기록에 '가중치 변경'이 남지 않게)
    onDecide('select', String(n), isAll ? '1,1,1,1' : weights)
  }
  return (
    <section ref={box} aria-label="고를 개수 확인" className="overflow-hidden rounded-[10px] border border-[#9fb8ec] bg-white px-6 pb-6">
      <div className="-mx-6 mb-5 flex items-center gap-2.5 bg-accent px-6 py-3 text-[13px] text-white">
        <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="#fff" strokeWidth="2">
          <path d="M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z" />
        </svg>
        <span>사용자 확인 단계 · 진단을 보고 고를 개수를 정합니다</span>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="m-0 text-lg font-semibold">고를 개수 확인</h2>
        <span className="rounded-xl bg-accent-soft px-2.5 py-1 text-xs text-accent-ink">사용자 확인 필요</span>
      </div>
      <div className="mt-3">
        <Markdown text={shownBody} />
      </div>
      <p className="mt-4 mb-0 rounded-md bg-line-soft px-3.5 py-2.5 text-[13px] leading-normal text-ink">
        <b>무엇을 보고 고르나:</b> 짧게 끝낸 시범, 덜 멈춘 시범, 덜 돌아간 시범, 그리퍼를 덜 여닫은 시범에 높은 점수를 주고, 물체 처음 위치의 칸마다 나눠 고릅니다.
        아래의 '실험함'과 '근거 없음'은 이렇게 고른 데이터로 <b>학습했을 때의 성공률을 실험으로 확인했는지</b>를 말합니다.
      </p>
      {plans.length > 0 && (
        <fieldset className="m-0 mt-5 border-0 p-0">
          <legend className="mb-2 p-0 text-[15px] font-semibold">몇 개를 고를지</legend>
          <div className="grid gap-3 sm:grid-cols-3">
            {plans.map((p) => {
              const on = Number(value) === p.budget
              return (
                <button
                  key={p.budget}
                  type="button"
                  aria-pressed={on}
                  onClick={() => {
                    setValue(String(p.budget))
                    setErr(null)
                  }}
                  className={`flex cursor-pointer flex-col gap-1.5 rounded-md border p-3 text-left ${on ? 'border-accent bg-accent-soft' : 'border-field bg-white'}`}
                >
                  <span className="text-[15px] font-semibold text-ink">{custom ? p.label.replace(' (추천)', '') : p.label}</span>
                  <span className="text-[13px] leading-normal text-[#475060]">{custom && !p.all ? '근거 없음 (가중치 변경)' : p.evidence}</span>
                  <span className="mt-auto text-xs text-sub">정식 학습 1묶음 예상 약 {p.minutes}분</span>
                </button>
              )
            })}
          </div>
        </fieldset>
      )}
      {runId && (
        <details className="mt-4 rounded-md border border-line px-3.5 py-3">
          <summary className="cursor-pointer text-[15px] font-semibold">품질 신호 가중치 {custom ? '(바꿈 · 근거 없음)' : '(기본)'}</summary>
          <p className="mt-2 mb-3 text-[13px] text-sub">
            0은 그 신호를 쓰지 않고, 숫자가 클수록 크게 봅니다. 네 값의 비율이 같으면 기본과 같습니다.{isAll ? ' 전체를 쓰면 가중치는 결과에 영향이 없습니다.' : ''}
          </p>
          <div className="flex flex-wrap gap-4">
            {SIGNALS.map((name, i) => (
              <label key={name} className="flex flex-col gap-1.5 text-[13px] text-[#475060]">
                {name}
                <select
                  value={w[i]}
                  onChange={(e) => {
                    setW(w.map((x, j) => (j === i ? Number(e.target.value) : x)))
                    setErr(null)
                  }}
                  className="h-10 w-24 rounded-md border border-field bg-white px-2 text-[15px] text-ink"
                >
                  {[0, 1, 2, 3].map((v) => (
                    <option key={v} value={v}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>
        </details>
      )}
      {custom && (
        <p role="status" className="mt-3 mb-0 rounded-md bg-line-soft px-3.5 py-2.5 text-[13px] text-ink">
          {!(Number.isInteger(Number(value)) && Number(value) >= 10) ? '고를 개수를 넣으면 바뀌는 시범 수를 보여 줍니다' : seen?.key === key ? seen.text : '바뀌는 시범 수 계산 중'} · <b>근거 없음</b>: 추천 개수와 실험 결과는 기본 가중치의 것이라 이번 선별에는 해당하지 않습니다.
        </p>
      )}
      {diag?.methods_md && (
        <div className="mt-4">
          <Markdown text={diag.methods_md} />
        </div>
      )}
      {diag?.dataset && <PastExperiments dataset={diag.dataset} />}
      <form
        className="mt-5 flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        <label className="flex flex-col gap-1.5 text-[13px] text-[#475060]">
          고를 개수
          <input
            type="number"
            inputMode="numeric"
            min={10}
            value={value}
            onChange={(e) => {
              setValue(e.target.value)
              setErr(null)
            }}
            aria-invalid={!!err}
            className="h-11 w-32 rounded-md border border-field bg-white px-3 text-[15px] text-ink tabular-nums"
          />
        </label>
        <button
          type="submit"
          className="h-11 cursor-pointer rounded-md bg-accent px-[22px] text-[15px] font-semibold text-white"
        >
          {isAll ? '선별 없이 전체로 진행' : '이 개수로 고르기'}
        </button>
        <button
          type="button"
          onClick={() => onDecide('cancel', value, weights)}
          className="h-11 cursor-pointer rounded-md border border-field bg-white px-[18px] text-[15px] text-ink"
        >
          취소
        </button>
      </form>
      {err && <p role="alert" className="mt-2 mb-0 text-[13px] text-danger">{err}</p>}
      <p className="mt-4 mb-0 text-[13px] text-sub">
        고르면 바로 선별·검수하고 학습 키트를 만듭니다. 학습은 하지 않으며 GPU를 쓰지 않습니다. 개수는 10부터 선별 후보 수까지이며, 후보 수를 그대로 넣으면 선별하지 않습니다.
      </p>
    </section>
  )
}

// 이 데이터로 남긴 실험·점검 기록. 개수를 정하는 데 참고만 하고, 추천 개수와 수치에는 쓰지 않는다
function PastExperiments({ dataset }: { dataset: string }) {
  const [h, setH] = useState<History | null>(null)
  useEffect(() => {
    let on = true
    getHistory(dataset)
      .then((x) => on && setH(x))
      .catch(() => on && setH(null))
    return () => {
      on = false
    }
  }, [dataset])
  if (!h) return null
  if (h.status === 'none')
    return <p className="mt-4 mb-0 rounded-md border border-line px-3.5 py-3 text-[13px] text-[#475060]">이 데이터로 학습한 실험이 없습니다. 학습 키트의 비교 노트북으로 직접 확인할 수 있습니다.</p>
  const pct = (v: number | null) => (v === null ? '-' : `${(v * 100).toFixed(1)}%`)
  return (
    <details className="mt-4 rounded-md border border-line px-3.5 py-3">
      <summary className="cursor-pointer text-[15px] font-semibold">이 데이터의 개수별 학습 결과 {h.rows.length}건</summary>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full border-collapse text-left text-[13px] text-ink tabular-nums">
          <thead>
            <tr className="text-sub">
              {['고른 개수', '선별', '무작위', '전체 데이터', '선별 − 무작위', '실험 날짜'].map((t) => (
                <th key={t} className="border-b border-line py-1.5 pr-3 font-normal">{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {h.rows.map((x) => (
              <tr key={x.budget}>
                <td className="py-1.5 pr-3 font-semibold">{x.budget}개</td>
                <td className="py-1.5 pr-3">{pct(x.curated)}</td>
                <td className="py-1.5 pr-3">{pct(x.random)}</td>
                <td className="py-1.5 pr-3">{pct(x.full)}</td>
                <td className="py-1.5 pr-3">
                  {x.diff === null ? '-' : `${x.diff >= 0 ? '+' : ''}${(x.diff * 100).toFixed(1)}%p (${x.differs ? '차이 있음' : '구분 불가'})`}
                </td>
                <td className="py-1.5">{x.date ?? '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {h.notices.map((n) => (
        <p key={n} className="mt-2 mb-0 text-[13px] text-sub">{n}.</p>
      ))}
    </details>
  )
}

// ---------- 보고: 최종 답변(학습 키트·근거·수집 계획) + 학습 결과 올리기 → 판정 ----------

function Report({ answer, chosen, reweighted, sid, onReset }: { answer: string; chosen: string | null; reweighted: boolean; sid: string; onReset: () => void }) {
  return (
    <>
      <section className={`${card} p-6`}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="m-0 text-lg font-semibold">보고</h2>
          {chosen && <span className="rounded-xl bg-ok-soft px-2.5 py-1 text-xs text-ok-ink">개수 확정 · {chosen}개{reweighted ? ' · 가중치 변경 (근거 없음)' : ''}</span>}
        </div>
        <div className="mt-3">{answer ? <Markdown text={answer} /> : <p className="text-sm text-sub">답변이 비어 있습니다.</p>}</div>
        <button type="button" onClick={onReset} className={`${btnLine} mt-4`}>
          새 요청
        </button>
      </section>
      {chosen && sid && <ResultUpload sid={sid} reweighted={reweighted} />}
    </>
  )
}

// ---------- 근거 문서: 검색된 문단과 지식베이스 원문 ----------

function EvidencePanel({ docs }: { docs: Evidence[] }) {
  const [open, setOpen] = useState<Evidence | null>(null)
  const [full, setFull] = useState<string | null>(null)
  const [showFull, setShowFull] = useState(false)
  useEffect(() => {
    setOpen(null)
  }, [docs])
  useEffect(() => {
    setFull(null)
    setShowFull(false)
  }, [open])

  const toggleFull = async () => {
    if (!open) return
    if (!showFull && full == null) {
      try {
        setFull((await getDoc(open.file)).content ?? '')
      } catch (e) {
        setFull(`문서를 불러오지 못했습니다: ${(e as Error).message}`)
      }
    }
    setShowFull((s) => !s)
  }

  const host = (u: string | null) => {
    try {
      return u ? new URL(u).host : '출처 없음'
    } catch {
      return u ?? '출처 없음'
    }
  }

  if (open)
    return (
      <section aria-label="근거 문서 보기" className="rounded-[10px] border border-[#9fb8ec] bg-white p-5">
        <div className="flex items-center justify-between gap-2">
          <button type="button" onClick={() => setOpen(null)} className="h-8 cursor-pointer rounded-md border border-[#d5dae0] bg-white px-2.5 text-[13px]">
            ‹ 목록
          </button>
          <span className="font-mono text-[11px] text-sub">{open.file}</span>
        </div>
        <h2 className="mt-3.5 mb-0 text-base leading-snug font-semibold">{open.title}</h2>
        <div className="mt-1.5 text-xs text-sub">
          {[open.doc_type, open.score != null ? `관련도 ${open.score.toFixed(2)}` : null, open.retrieved ? `수집 ${open.retrieved}` : null].filter(Boolean).join(' · ')}
        </div>
        <div className="mt-4 text-xs text-sub">답변에 쓰인 문단{open.section ? ` · ${open.section}` : ''}</div>
        <blockquote className="mt-2 mb-0 rounded-md border border-[#d6e2fa] bg-[#f3f6fd] px-3.5 py-3 text-[13px] leading-[1.7] whitespace-pre-line text-[#22282f]">
          {open.chunk}
        </blockquote>
        {showFull && full != null && (
          <div className="mt-3.5 max-h-[220px] overflow-y-auto rounded-md border border-line-soft px-3.5 py-3 text-[13px] leading-[1.7] whitespace-pre-line text-body">
            {full}
          </div>
        )}
        <div className="mt-4 flex flex-col gap-2">
          {open.source_url && (
            <a
              href={open.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex h-10 items-center justify-center gap-1.5 rounded-md bg-ink text-sm font-medium text-white hover:no-underline"
            >
              원문 페이지 열기 <span aria-hidden="true">↗</span>
            </a>
          )}
          <button type="button" onClick={toggleFull} className="h-10 cursor-pointer rounded-md border border-field bg-white text-sm">
            {showFull ? '문서 전체 접기' : '지식베이스 문서 전체 보기'}
          </button>
        </div>
        {open.source_url && <div className="mt-2.5 font-mono text-[11px] [overflow-wrap:anywhere] text-sub">{open.source_url}</div>}
      </section>
    )

  return (
    <section className={`${card} p-5`}>
      <h2 className="m-0 mb-1 text-[15px] font-semibold">근거 문서</h2>
      {docs.length === 0 ? (
        <p className="m-0 text-xs text-sub">요청을 보내면 검색된 문서가 여기에 나옵니다.</p>
      ) : (
        <>
          <p className="mt-0 mb-3 text-xs text-sub">누르면 답변에 쓰인 문단과 원문을 볼 수 있습니다</p>
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {docs.map((d, i) => (
              <li key={`${d.file}-${i}`}>
                <button
                  type="button"
                  onClick={() => setOpen(d)}
                  className="flex w-full cursor-pointer items-start gap-2.5 rounded-lg border border-line bg-white px-3 py-2.5 text-left hover:border-[#c5d3f0]"
                >
                  <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="#1f5bd6" strokeWidth="1.6" className="mt-px flex-none">
                    <path d="M7 3h7l5 5v13H7z" />
                    <path d="M14 3v5h5" />
                    <path d="M10 13h6M10 17h6" />
                  </svg>
                  <span className="min-w-0 flex-1">
                    <span className="block text-[13px] font-medium text-ink">{d.title}</span>
                    <span className="mt-0.5 block text-xs text-sub">
                      {host(d.source_url)}
                      {d.score != null ? ` · 관련도 ${d.score.toFixed(2)}` : ''}
                    </span>
                  </span>
                  <span aria-hidden="true" className="text-base text-muted">
                    ›
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

// ---------- 내 데이터 올리기: robomimic hdf5를 올리면 요청 문장에 파일 이름을 넣는다 ----------

function DataUpload({ disabled, onUploaded }: { disabled: boolean; onUploaded: (name: string) => void }) {
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const [intake, setIntake] = useState<Intake | null>(null)
  const onFile = async (f: File | undefined) => {
    if (!f) return
    setMsg(null)
    setIntake(null)
    if (!f.name.toLowerCase().endsWith('.hdf5')) {
      setMsg({ ok: false, text: '지원하지 않는 형식입니다. 대안: robomimic 형식의 .hdf5 (low_dim) 파일을 골라 주세요' })
      return
    }
    // 서버는 영문·숫자·_.- 이름만 받는다. 다른 글자는 _로 바꾼다
    const name = f.name.replace(/\.hdf5$/i, '').replace(/[^0-9A-Za-z_.-]/g, '_').replace(/^[^0-9A-Za-z]+/, '') || 'my_data'
    setBusy(true)
    try {
      const r = await fetch(`/api/data?name=${encodeURIComponent(name + '.hdf5')}`, { method: 'POST', body: f })
      const j = await r.json()
      if (!r.ok) throw new Error(j?.detail ?? `올리기 실패 ${r.status}`)
      const report = j.support as Intake
      setIntake(report)
      const head = `올림: ${j.file_name} (${j.size_mb}MB, 시범 ${j.n_demos}개).`
      if (report.problems.some((p) => p.code === 'LIBERO')) {
        // 선별은 막히지만 요청을 보내면 대화에 진단이 나온다
        setMsg({ ok: true, text: `${head} LIBERO 파일이라 진단만 합니다. 요청을 보내면 진단을 보여 드립니다` })
        onUploaded(j.file_name)
        return
      }
      if (!report.supported) {
        setMsg({ ok: false, text: `${head} 접수 점검에서 막혀 선별할 수 없습니다` })
        return
      }
      setMsg({ ok: true, text: `${head} 접수 점검을 통과했습니다. 요청을 보내면 이 파일을 분석합니다` })
      onUploaded(j.file_name)
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message })
    } finally {
      setBusy(false)
    }
  }
  return (
    <div id="upload" className="mt-3 flex scroll-mt-24 flex-wrap items-center gap-3">
      <label className={`inline-flex h-8 items-center rounded-2xl border border-dashed border-[#b5bdc7] bg-white px-3 text-[13px] text-body ${disabled || busy ? 'opacity-60' : 'cursor-pointer'}`}>
        {busy ? '올리는 중' : '내 데이터 올리기 (.hdf5)'}
        <input type="file" accept=".hdf5" className="sr-only" disabled={disabled || busy} onChange={(e) => onFile(e.target.files?.[0])} />
      </label>
      {msg && <span role="status" className={`text-[13px] ${msg.ok ? 'text-ok-ink' : 'text-danger'}`}>{msg.text}</span>}
      {intake && !intake.supported && !intake.problems.some((p) => p.code === 'LIBERO') && (
        <ul aria-label="접수 점검 결과" className="m-0 flex w-full list-none flex-col gap-2 rounded-md border border-[#e8b4ad] bg-white p-3.5 text-[13px]">
          {intake.problems.map((p) => (
            <li key={p.reason}>
              <div className="text-danger">{p.reason}</div>
              <div className="text-body">대안: {p.alternative}</div>
            </li>
          ))}
        </ul>
      )}
      {intake?.supported && intake.warnings.map((w) => <p key={w} className="m-0 w-full text-[13px] text-warn-ink">주의: {w}</p>)}
    </div>
  )
}
