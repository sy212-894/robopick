import type { Call } from '../lib/tools'

// 도구 사용 카드: 도구 이름, 입력, 결과 요약, 걸린 시간, 상태. 펼치면 결과 원문 앞부분
export default function ToolCards({ calls, ended }: { calls: Call[]; ended: boolean }) {
  if (calls.length === 0) return null
  return (
    <div className="mt-4 border-t border-line-soft pt-4">
      <h3 className="m-0 mb-2 text-[13px] font-semibold">도구 사용 {calls.length}회</h3>
      <ul className="m-0 grid list-none gap-2 p-0 sm:grid-cols-2">
        {calls.map((c) => {
          const [state, cls] = c.failed
            ? ['실패', 'text-danger']
            : c.done
              ? ['성공', 'text-ok']
              : ended
                ? ['끝을 받지 못함', 'text-sub']
                : ['진행 중', 'text-accent']
          return (
            <li key={c.id} className={`min-w-0 rounded-md border p-3 text-xs ${c.failed ? 'border-[#e8b4ad]' : 'border-line'}`}>
              <div className="flex items-baseline gap-2">
                <span className="min-w-0 flex-1 font-mono font-semibold text-ink [overflow-wrap:anywhere]">{c.name}</span>
                <span className={cls}>{state}</span>
                <span className="font-mono text-sub">{c.elapsed != null ? `${c.elapsed.toFixed(1)}초` : ''}</span>
              </div>
              <Pairs title="입력" rows={c.input} />
              <Pairs title="결과" rows={c.summary} />
              {c.raw && (
                <details className="mt-1.5">
                  <summary className="cursor-pointer text-sub">결과 원문</summary>
                  <pre className="m-0 mt-1 max-h-40 overflow-auto font-mono text-[11px] whitespace-pre-wrap text-body [overflow-wrap:anywhere]">{c.raw}</pre>
                </details>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function Pairs({ title, rows }: { title: string; rows?: [string, string][] }) {
  if (!rows?.length) return null
  return (
    <dl className="m-0 mt-1.5 grid grid-cols-[auto_minmax(0,1fr)] gap-x-2 gap-y-0.5">
      <dt className="col-span-2 text-sub">{title}</dt>
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="font-mono text-muted">{k}</dt>
          <dd className="m-0 font-mono text-body [overflow-wrap:anywhere]">{v}</dd>
        </div>
      ))}
    </dl>
  )
}
