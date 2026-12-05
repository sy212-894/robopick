import { getSupport } from '../lib/api'
import { useApi } from '../lib/fmt'

// 선별하기 첫 화면의 지원 범위. 내용은 접수 점검과 같은 파일(support.json)에서 온다. '확인하지 않음' 묶음은 화면에 내지 않는다
const GROUP_STYLE: Record<string, string> = {
  yes: 'border-t-ok',
  partial: 'border-t-accent',
  no: 'border-t-danger',
}

export default function SupportRange() {
  const { data, error } = useApi(getSupport)
  return (
    <section aria-label="지원 범위" className="dot-grid mb-6 rounded-[10px] border border-line bg-white p-7">
      <h2 className="m-0 mb-2 text-[30px] font-bold">가능한 데이터셋</h2>
      {error && <p role="alert" className="text-sm text-danger">지원 범위를 불러오지 못했습니다. 중계 서버가 켜져 있는지 확인해 주세요.</p>}
      {data && (
        <>
          <p className="m-0 mb-6 text-base text-sub">읽는 형식: {data.format}</p>
          <div className="flex flex-col gap-3">
            {data.groups
              .filter((g) => g.key in GROUP_STYLE)
              .map((g) => (
                <div key={g.key} className={`grid gap-x-5 rounded-[10px] border border-t-4 border-line bg-white p-5 md:grid-cols-[110px_minmax(0,1fr)] ${GROUP_STYLE[g.key]}`}>
                  <h3 className="m-0 mb-3 text-[17px] font-semibold">{g.title}</h3>
                  <ul className="m-0 grid list-none gap-4 p-0 sm:grid-cols-2 lg:grid-cols-4">
                    {g.rows.map((r) => (
                      <li key={r.item}>
                        <div className="text-sm font-medium">{r.item}</div>
                        <div className="text-[13px] leading-[1.6] text-sub">{r.detail}</div>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
          </div>
        </>
      )}
    </section>
  )
}
