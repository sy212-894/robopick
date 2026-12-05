import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getFormat } from '../lib/api'
import { useApi } from '../lib/fmt'

// 진단만 하는 새 형식(LIBERO, LeRobot)의 상세. 숫자는 모두 /api/formats의 것이다

const SIGNALS: [key: 'length' | 'idle_ratio' | 'path_length' | 'gripper_switches', label: string][] = [
  ['length', '길이'],
  ['idle_ratio', '정지 비율'],
  ['path_length', '이동 거리'],
  ['gripper_switches', '그리퍼 개폐'],
]
const FIRST = 10
const cell = 'border-b border-line-soft px-3 py-2 text-right'
const head = 'border-b border-line px-3 py-2 text-right font-medium text-sub'
const round = (x: number) => Number(x.toFixed(3))

export default function Format() {
  const { id = '' } = useParams()
  return <Detail key={id} id={id} />
}

function Detail({ id }: { id: string }) {
  const { data: d, error } = useApi(() => getFormat(id))
  const [all, setAll] = useState(false)
  const order = d ? (all ? d.reference_order : d.reference_order.slice(0, FIRST)) : []
  return (
    <main className="mx-auto max-w-[1200px] px-8 pt-12 pb-24">
      <div className="mb-4 text-sm text-sub">
        <Link to="/datasets">데이터셋</Link> / {d?.name ?? id}
      </div>
      {error && <p role="alert" className="text-sm text-danger">진단을 불러오지 못했습니다. 중계 서버와 데이터 폴더를 확인해 주세요.</p>}
      {!d && !error && <p className="text-sm text-sub">진단하는 중</p>}
      {d && (
        <div className="flex flex-col gap-10">
          <header>
            <div className="mb-3 flex flex-wrap gap-2 text-[13px]">
              <span className="rounded-full border border-field px-3 py-1">{d.format === 'libero' ? 'LIBERO' : 'LeRobot (관절 기준)'}</span>
              <span className="rounded-full border border-[#e8b4ad] px-3 py-1 text-danger">근거 없음</span>
            </div>
            <h1 className="m-0 mb-2 text-[30px] font-semibold">{d.name}</h1>
            <p className="m-0 mb-2 text-[13px] break-all text-sub">
              파일 이름 <span className="font-mono">{d.id}</span>
              {d.task ? ` · 파일에 적힌 작업 설명 "${d.task}"` : ''}
            </p>
            <p className="m-0 text-[15px] text-body">
              시범 {d.n_demos}개{d.robot ? ` · 로봇 ${d.robot}` : ''} · 진단만 합니다. {d.not_provided.join(', ')}은 만들지 않습니다.
            </p>
          </header>

          <section aria-label="신호">
            <h2 className="m-0 mb-3 text-xl font-semibold">시범의 신호</h2>
            <table className="w-full max-w-[640px] border-collapse text-sm">
              <thead>
                <tr>
                  <th className={`${head} text-left`}>신호</th>
                  <th className={head}>최소</th>
                  <th className={head}>가운데</th>
                  <th className={head}>최대</th>
                </tr>
              </thead>
              <tbody>
                {SIGNALS.map(([k, label]) => (
                  <tr key={k}>
                    <td className={`${cell} text-left`}>{label}</td>
                    <td className={cell}>{d.signals[k].min}</td>
                    <td className={cell}>{d.signals[k].median}</td>
                    <td className={cell}>{d.signals[k].max}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <ul className="mt-4 flex flex-col gap-1.5 pl-5 text-sm leading-relaxed text-body">
              {d.constant_signals.length > 0 && <li>모든 시범의 값이 같아 순서에 영향이 없는 신호: {d.constant_signals.join(', ')}</li>}
              {d.excluded_motionless && d.excluded_motionless.length > 0 && (
                <li>
                  팔이 움직이지 않아 위 표와 참고 순서에서 뺀 시범 {d.excluded_motionless.length}개: {d.excluded_motionless.join(', ')}
                </li>
              )}
              {d.duplicate_pairs != null && <li>손끝 경로가 거의 같은 시범 {d.duplicate_pairs}쌍 (2cm 기준은 Can 데이터의 값)</li>}
              {d.object_start_spread && (
                <li>
                  물체 처음 위치의 폭:{' '}
                  {Object.entries(d.object_start_spread)
                    .map(([name, v]) => `${name} x ${v.x_range_m}m, y ${v.y_range_m}m`)
                    .join(' / ')}
                </li>
              )}
              {d.missing && <li>쓰지 못한 것: {d.missing.join(', ')}</li>}
              {d.format === 'lerobot' && <li>이동 거리와 정지 비율은 관절 값의 변화입니다. 다른 형식이나 다른 로봇의 값과 비교할 수 없습니다</li>}
            </ul>
          </section>

          <section aria-label="참고 순서">
            <h2 className="m-0 mb-2 text-xl font-semibold">검증 안 된 참고 순서</h2>
            <p className="m-0 mb-1 text-sm text-danger">{d.notice}.</p>
            <p className="m-0 mb-4 text-sm text-body">
              길이가 짧고, 덜 멈추고, 덜 돌아가고, 그리퍼를 덜 여닫은 순서입니다. 작업에 성공했는지는 보지 않습니다.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full max-w-[820px] border-collapse text-sm">
                <thead>
                  <tr>
                    <th className={`${head} text-left`}>순서</th>
                    <th className={`${head} text-left`}>시범</th>
                    {SIGNALS.map(([k, label]) => (
                      <th key={k} className={head}>
                        {label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {order.map((o) => (
                    <tr key={o.id}>
                      <td className={`${cell} text-left`}>{o.rank}</td>
                      <td className={`${cell} text-left font-mono text-[13px]`}>{o.id}</td>
                      {SIGNALS.map(([k]) => (
                        <td key={k} className={cell}>
                          {round(o[k])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {d.reference_order.length > FIRST && (
              <button type="button" onClick={() => setAll(!all)} className="mt-3 h-9 cursor-pointer rounded-md border border-field bg-white px-4 text-sm">
                {all ? `앞 ${FIRST}개만 보기` : `전체 ${d.reference_order.length}개 보기`}
              </button>
            )}
          </section>
        </div>
      )}
    </main>
  )
}
