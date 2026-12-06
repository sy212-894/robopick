import { useEffect, useState, type ReactNode } from 'react'

// 공개 모드(서버의 ROBOPICK_PUBLIC=1)일 때만 동작한다. 꺼져 있으면 아무것도 보이지 않고 화면이 그대로 열린다.
// 공개 모드에서는 접속 코드를 입력해야 화면이 열리고, 위쪽에 AI 고지 한 줄이 계속 보인다.
type Pub = { public: boolean; authed?: boolean; notice?: string }

export default function PublicGate({ children }: { children: ReactNode }) {
  const [pub, setPub] = useState<Pub | null>(null)
  const [code, setCode] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const load = () =>
    fetch('/api/public')
      .then((r) => (r.ok ? r.json() : { public: false }))
      .then(setPub)
      .catch(() => setPub({ public: false }))
  useEffect(() => {
    load()
  }, [])

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      const r = await fetch('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code }) })
      if (r.ok) {
        setCode('')
        await load()
      } else {
        const j = await r.json().catch(() => ({}))
        setErr(j?.detail ?? `오류 ${r.status}`)
      }
    } finally {
      setBusy(false)
    }
  }

  if (!pub) return null
  if (!pub.public) return <>{children}</>
  if (!pub.authed) {
    return (
      <main className="mx-auto grid min-h-screen max-w-sm content-center gap-4 px-6">
        <h1 className="text-xl font-semibold text-ink">RoboPick 시범 사용</h1>
        <p className="text-sm text-sub">초대받은 분만 쓸 수 있습니다. 받은 접속 코드를 입력하세요.</p>
        <form onSubmit={submit} className="grid gap-3">
          <input
            type="password"
            autoFocus
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="접속 코드"
            aria-label="접속 코드"
            className="rounded-md border border-field px-3 py-2 text-sm"
          />
          <button disabled={busy || !code} className="rounded-md bg-accent px-3 py-2 text-sm font-medium text-white disabled:opacity-50">
            들어가기
          </button>
        </form>
        {err && <p role="alert" className="text-sm text-danger">{err}</p>}
      </main>
    )
  }
  return (
    <>
      <div role="note" className="bg-warn-soft px-4 py-1.5 text-center text-[13px] text-warn-ink">{pub.notice}</div>
      {children}
    </>
  )
}
