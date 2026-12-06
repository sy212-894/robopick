"""사람 승인 기록 옮기기 (8-2). Paperclip에서 사람이 승인한 기록을 읽어, 서버가 인정하는 확정 기록으로 옮겨 적는다.

MCP 도구가 아니다. 직원 입구(employee_server)에는 올라가지 않는다. 사람(또는 승인 뒤에 도는 스크립트)이 터미널에서 부른다.
  python -m curation_tools.approval_bridge selection --issue ROB-12 --session PC-ROB-12 --run-id R-... --count 135 [--weights 1,1,1]
  python -m curation_tools.approval_bridge ragas --issue ROB-13 --session PC-ROB-13 --eval-run baseline --limit 3 --max-usd 0.05

검사: 이슈의 승인 단계가 승인으로 끝났고, 제안 댓글(실행 ID와 개수가 적힌 것)이 승인보다 먼저 있어야 한다.
한계: Paperclip을 로컬 신뢰 모드로 돌려 이 컴퓨터에서 오는 요청은 모두 사람(local-board)으로 보인다. 그래서 이 기록은
'Paperclip 화면에서 승인된 이슈가 있다'는 증거이지, 누른 사람이 사람이라는 기술적 증명이 아니다. 사람이 직접 눌렀는지는 사용자 확인으로 따로 남긴다.
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.request

from curation_tools import employees as EMP
from curation_tools import ragas_cost as RC
from curation_tools import select_demos as S
from curation_tools import server as SRV

BASE = "http://127.0.0.1:3100/api"
COMPANY = "a33e9891-7fea-474d-b790-36ace15e6803"


def _get(path: str):
    with urllib.request.urlopen(f"{BASE}{path}", timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch(identifier: str) -> dict:
    """이슈, 댓글, 활동 기록을 읽는다 (읽기 전용)."""
    issues = _get(f"/companies/{COMPANY}/issues")
    found = [i for i in issues if i.get("identifier") == identifier]
    if not found:
        raise ValueError(f"이슈를 찾을 수 없음: {identifier}")
    iid = found[0]["id"]
    return {"issue": _get(f"/issues/{iid}"), "comments": _get(f"/issues/{iid}/comments"),
            "activity": _get(f"/issues/{iid}/activity")}


def approval_time(data: dict) -> str:
    """승인 단계가 끝난 때. 이슈가 승인으로 끝나지 않았으면 오류."""
    issue = data["issue"]
    state = issue.get("executionState") or {}
    policy = issue.get("executionPolicy") or {}
    stages = [s for s in policy.get("stages", []) if s.get("type") == "approval"]
    if not stages:
        raise ValueError("이 이슈에는 사람 승인 단계가 없다")
    if state.get("status") != "completed" or state.get("lastDecisionOutcome") != "approved":
        raise ValueError("이 이슈의 사람 승인이 아직 끝나지 않았다 (상태: "
                         f"{state.get('status')}, 마지막 결정: {state.get('lastDecisionOutcome')})")
    if not all(s["id"] in state.get("completedStageIds", []) for s in stages):
        raise ValueError("승인 단계가 완료 목록에 없다")
    times = []
    for a in data["activity"]:
        to = (((a.get("details") or {}).get("changes") or {}).get("executionState") or {}).get("to") or {}
        if a.get("action") == "issue.updated" and a.get("actorType") == "user" and to.get("lastDecisionOutcome") == "approved" \
                and to.get("status") == "completed":
            times.append(a["createdAt"])
    if not times:
        raise ValueError("활동 기록에서 사람의 승인 결정을 찾지 못했다")
    return max(times)


def verify(data: dict, must_contain: list[str]) -> dict:
    """승인이 '이 제안'에 대한 것인지 본다: must_contain이 모두 적힌 직원(사람 아님)의 제안 댓글이 승인보다 먼저 올라와 있어야 한다.
    승인 뒤에 올라온 댓글(검수 판정이 제안 문구를 인용하는 경우 등)은 제안으로 세지 않고, 승인을 만들어 주지도 못한다."""
    when = approval_time(data)
    matching = [c for c in data["comments"] if c.get("authorType") != "user" and all(m in c.get("body", "") for m in must_contain)]
    if not matching:
        raise ValueError(f"승인 대상 제안 댓글이 없다 (다음이 모두 적힌 댓글 필요: {must_contain})")
    before = [c for c in matching if c["createdAt"] <= when]
    if not before:
        raise ValueError("제안이 승인보다 나중에 올라왔다. 바뀐 제안을 다시 승인받아야 한다")
    last = max(before, key=lambda c: c["createdAt"])
    return {"approved_at": when, "proposal_comment": last["id"], "issue": data["issue"].get("identifier")}


def _require_session(session: str) -> None:
    if not EMP.session_re().match(session):
        raise ValueError("session은 PC-티켓번호 형식 (예: PC-ROB-12)")


def record_selection(data: dict, session: str, run_id: str, count: int, weights: str = "") -> dict:
    _require_session(session)
    w = S.parse_weights(weights) if weights else None
    must = [run_id, f"{count}개"]
    proof = verify(data, must)
    detail = f"개수 확정 {count}개" + (f" 가중치 [{', '.join(map(str, w))}]" if w else "") + f" (Paperclip {proof['issue']} 승인)"
    SRV.write_event({"session_id": session, "tool": "approval_bridge", "event": "agent_log", "stage": "approval",
                     "agent_event": "approved", "run_id": run_id, "detail": detail, "source": "paperclip", **proof})
    return {"ok": True, "detail": detail, **proof}


def record_ragas(data: dict, session: str, eval_run: str, limit: int, max_usd: float) -> dict:
    _require_session(session)
    est = RC.estimate(eval_run, limit)
    if est["estimated_usd"] > max_usd:
        raise ValueError(f"예상 비용 {est['estimated_usd']}달러가 승인 상한 {max_usd}달러보다 크다")
    proof = verify(data, ["ragas_eval", eval_run, f"{limit}문항", f"{max_usd}달러"])
    SRV.write_event({"session_id": session, "tool": "approval_bridge", "event": "cost_approved", "kind": "ragas",
                     "eval_run": eval_run, "limit": limit, "max_usd": max_usd, "estimated_usd": est["estimated_usd"],
                     "source": "paperclip", **proof})
    return {"ok": True, **est, **proof}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="kind", required=True)
    s = sub.add_parser("selection")
    s.add_argument("--issue", required=True); s.add_argument("--session", default=None)
    s.add_argument("--run-id", required=True); s.add_argument("--count", type=int, required=True)
    s.add_argument("--weights", default="")
    g = sub.add_parser("ragas")
    g.add_argument("--issue", required=True); g.add_argument("--session", default=None)
    g.add_argument("--eval-run", required=True); g.add_argument("--limit", type=int, required=True)
    g.add_argument("--max-usd", type=float, required=True)
    a = p.parse_args()
    data = fetch(a.issue)
    if not a.session:  # 요청 티켓(부모)의 대화 ID로 자동 환산
        from curation_tools.employee_server import request_session
        a.session = request_session("PC-" + a.issue)
        print("대화 ID:", a.session)
    out = record_selection(data, a.session, a.run_id, a.count, a.weights) if a.kind == "selection" \
        else record_ragas(data, a.session, a.eval_run, a.limit, a.max_usd)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
