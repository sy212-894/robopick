import { useState } from 'react'
import { postResult, type Judgement } from '../lib/api'
import { pct, pp, signed } from '../lib/fmt'

const card = 'rounded-[10px] border border-line bg-white'

// 사용자가 학습 키트로 학습한 뒤 결과 파일을 올리면 판정한다 (선별·무작위·전체면 선별 효과 판정, 선별만이면 결과 확인)
export default function ResultUpload({ sid, reweighted }: { sid: string; reweighted: boolean }) {
  const [res, setRes] = useState<Judgement | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const onFile = async (f: File | undefined) => {
    if (!f) return
    setErr(null)
    setRes(null)
    if (!f.name.endsWith('.json')) {
      setErr('노트북이 만든 결과 파일(results_main·quick·confirm_<지문>.json)을 골라 주세요')
      return
    }
    setBusy(true)
    try {
      setRes(await postResult(sid, await f.text()))
    } catch (e) {
      setErr((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const names: Record<string, string> = { curated: '선별', random: '무작위', train: '전체' }
  const rateText = (rates: Judgement['rates']) =>
    Object.entries(rates)
      .map(([k, x]) => `${names[k] ?? k} ${pct(x!.rate)}`)
      .join(', ')
  const g = res?.gain_vs_random
  const d = res?.drop_vs_full
  return (
    <section aria-label="학습 결과 올리기" className={`${card} p-6`}>
      <h2 className="m-0 text-lg font-semibold">학습 결과 올리기</h2>
      <p className="mt-1.5 mb-0 text-sm text-[#475060]">
        노트북이 끝나면 결과 폴더(curation_results)의 결과 파일을 올립니다. 비교 학습이면 선별 효과를 판정하고, 선별만 학습했으면 {reweighted ? '성공률만 보여 줍니다 (가중치를 바꾼 선별은 비교할 실험이 없습니다).' : '성공률을 보여 주고, 우리가 실험한 데이터면 비슷한 결과를 함께 보여 줍니다.'} 빠른 시험과 확인 학습의 결과 파일도 여기에 올립니다.
      </p>
      <label className="mt-4 inline-flex h-10 cursor-pointer items-center rounded-md border border-field bg-white px-4 text-sm text-ink">
        {busy ? '판정 중' : '결과 파일 고르기'}
        <input type="file" accept=".json,application/json" className="sr-only" disabled={busy} onChange={(e) => onFile(e.target.files?.[0])} />
      </label>
      {err && <p role="alert" className="mt-3 mb-0 text-[13px] text-danger">{err}</p>}
      {res && (
        <div className="mt-5 border-t border-line-soft pt-4">
          <div className="flex flex-wrap items-center gap-2.5">
            <h3 className="m-0 text-[15px] font-semibold">{res.title}</h3>
            <span className="text-[13px] text-sub">
              {res.dataset}{res.budget == null ? '' : res.all_selected ? ` · 전체 ${res.budget}개 (선별 안 함)` : ` · 선별 ${res.budget}개`} · {res.epoch} epoch{res.platform ? ` · ${res.platform}` : ''}
            </span>
          </div>
          <table className="mt-3 w-full max-w-[520px] border-collapse text-sm tabular-nums">
            <tbody>
              {Object.entries(res.rates).map(([k, x]) => (
                <tr key={k}>
                  <td className="border-b border-line-soft py-2">{names[k] ?? k}</td>
                  <td className="border-b border-line-soft py-2 text-right font-medium">{pct(x!.rate)}</td>
                  <td className="border-b border-line-soft py-2 pl-3 text-right text-sub">
                    {x!.success}/{x!.rollouts} · {pct(x!.ci95[0])}~{pct(x!.ci95[1])}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {res.kind === 'effect' && (
            <ul className="mt-4 mb-0 flex list-none flex-col gap-2 p-0 text-sm">
              {g && (
                <li className="flex flex-wrap items-baseline gap-2.5">
                  <span className={`rounded px-2 py-0.5 text-xs ${g.verdict.startsWith('차이 있음') ? 'bg-ok-soft text-ok-ink' : 'bg-line-soft text-body'}`}>{g.verdict}</span>
                  <span>선별 − 무작위 {pp(g.diff, 1)}</span>
                  <span className="text-sub">(95% 신뢰구간 {signed(g.ci95[0], 1)} ~ {signed(g.ci95[1], 1)}%p)</span>
                </li>
              )}
              {d && (
                <li className="flex flex-wrap items-baseline gap-2.5">
                  <span className={`rounded px-2 py-0.5 text-xs ${d.confirmed ? 'bg-ok-soft text-ok-ink' : 'bg-line-soft text-body'}`}>
                    {d.confirmed ? '하락 기준 충족' : '하락 기준 확인 안 됨'}
                  </span>
                  <span>전체 − 선별 {pp(d.diff, 1)}</span>
                  <span className="text-sub">(신뢰구간 위쪽 끝 {signed(d.ci95[1], 1)}%p, 기준 +5%p 이하)</span>
                </li>
              )}
              {(res.missing ?? []).map((m) => (
                <li key={m} className="text-[13px] text-sub">{names[m] ?? m} 묶음 결과가 없어 그 비교는 하지 않았습니다</li>
              ))}
            </ul>
          )}
          {res.differences && res.differences.length > 0 && (
            <ul className="mt-4 mb-0 flex list-none flex-col gap-2 p-0 text-sm">
              {res.differences.map((x) => (
                <li key={x.label} className="flex flex-wrap items-baseline gap-2.5">
                  <span className="rounded bg-line-soft px-2 py-0.5 text-xs text-body">{x.text}</span>
                  <span>{x.label} {pp(x.diff, 1)}</span>
                  <span className="text-sub">(95% 신뢰구간 {signed(x.ci95[0], 1)} ~ {signed(x.ci95[1], 1)}%p)</span>
                </li>
              ))}
            </ul>
          )}
          {res.resources && (
            <p className="mt-3 mb-0 text-[13px] text-sub">GPU 메모리 최대 {res.resources.gpu_memory_peak_mb}MB ({res.resources.gpu_name})</p>
          )}
          {res.evidence && res.evidence.rows.length > 0 && (
            <div className="mt-4 text-[13px] text-body">
              <div className="text-sub">우리 실험의 비슷한 결과{res.evidence.same_plan ? ' (같은 학습 계획)' : ''}</div>
              <ul className="mt-1.5 mb-0 flex list-disc flex-col gap-1 pl-5">
                {res.evidence.rows.map((r) => (
                  <li key={`${r.dataset}-${r.budget}`}>
                    {r.dataset} · {r.budget}개 · {r.experiment}: {rateText(r.rates)}
                    {r.differs && <span className="block text-warn-ink">{r.differs}</span>}
                    {r.notice && <span className="block text-sub">{r.notice}</span>}
                    {r.previous && (
                      <span className="block text-sub">
                        이전 결과 · {r.previous.experiment}
                        {r.previous.conditions ? ` (${r.previous.conditions.epoch} epoch, 시험 ${r.previous.conditions.horizon} step)` : ''}:{' '}
                        {rateText(r.previous.rates)} · 지금 결과와 합산하지 않습니다
                      </span>
                    )}
                  </li>
                ))}
              </ul>
              {(res.evidence.reproduce ?? []).map((m) => (
                <p key={`${m.set}-${m.seed}`} className="mt-2 mb-0">
                  같은 학습 계획·같은 시드의 우리 실험({m.experiment}, 시드 {m.seed}) {m.ours}과 비교: 시험 {m.n}번 중{' '}
                  <b>{m.same_trials}번 결과가 같음</b>
                  {m.same_trials === m.n ? ' → 우리 실험을 그대로 재현했습니다' : ''}
                </p>
              ))}
            </div>
          )}
          {res.note && <p className="mt-3 mb-0 text-[13px] text-warn-ink">{res.note}</p>}
          <p className="mt-3 mb-0 text-xs text-sub">{res.kind === 'confirm' ? '성공률은 코드가 계산했습니다.' : '판정과 비교는 코드가 같은 시험 위치끼리 짝지어 계산했습니다.'} 결과는 이 대화의 기록에 남고, 우리 실험 결과는 바꾸지 않습니다.</p>
        </div>
      )}
    </section>
  )
}
