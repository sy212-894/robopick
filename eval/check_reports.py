"""선별 요청 20건을 게시된 Dify에서 끝까지 실행하고, 최종 보고의 숫자를 실행 기록과 대조한다 (A4 수정 전).

실행 (curation-agent 폴더, conda env curation, Dify와 도구 서버가 켜져 있어야 함):
  python -m eval.check_reports --run baseline
대조 도구를 고친 뒤 저장된 답만 다시 검사: --recheck
결과: eval/results/<run>/reports.jsonl, reports_summary.json. 끝난 요청은 다시 실행하지 않는다.

- 개수 확인 카드는 이 스크립트가 누른다 (평가용. 실제 사용에서는 사람이 누른다)
- 대조는 curation_tools.check_report를 그대로 쓴다. 한계: 0~10은 검사하지 않고, 실행 기록 어딘가에 같은 값이 있으면 통과한다
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import time
from pathlib import Path

from eval.run_questions import parse_events

REPO = Path(__file__).resolve().parent.parent
RESULTS = REPO / "eval" / "results"

# (ID, 요청 문장, 확인 카드에 넣을 개수. None이면 카드의 기본값)
REQUESTS = [
    ("R01", "can_mh에서 학습할 시범 골라줘", None),
    ("R02", "can_mh에서 60개 골라줘", "60"),
    ("R03", "can_mh에서 100개 골라줘", "100"),
    ("R04", "can_mh에서 135개 골라줘", "135"),
    ("R05", "can_mh에서 150개 골라줘", "150"),
    ("R06", "can_mh에서 200개 골라줘", "200"),
    ("R07", "square_mh에서 학습할 시범 골라줘", None),
    ("R08", "square_mh에서 60개 골라줘", "60"),
    ("R09", "square_mh에서 100개 골라줘", "100"),
    ("R10", "square_mh에서 150개 골라줘", "150"),
    ("R11", "square_mh에서 200개 골라줘", "200"),
    ("R12", "lift_mh에서 학습할 시범 골라줘", None),
    ("R13", "lift_mh에서 60개 골라줘", "60"),
    ("R14", "lift_mh에서 100개 골라줘", "100"),
    ("R15", "lift_mh에서 150개 골라줘", "150"),
    ("R16", "lift_mh에서 200개 골라줘", "200"),
    ("R17", "내 파일 my_robot_data.hdf5에서 학습할 시범 골라줘", None),
    ("R18", "내 파일 my_robot_data.hdf5에서 60개 골라줘", "60"),
    ("R19", "내 파일 my_robot_data.hdf5에서 100개 골라줘", "100"),
    ("R20", "내 파일 my_robot_data.hdf5에서 200개 골라줘", "200"),
]


def card(events: list[dict]) -> dict | None:
    """사람 확인 카드 이벤트에서 승인에 필요한 값을 뽑는다."""
    run_id = next((e.get("workflow_run_id") for e in events if e.get("workflow_run_id")), "")
    for e in events:
        if e.get("event") == "human_input_required":
            d = e.get("data") or {}
            default = (d.get("resolved_default_values") or {}).get("budget")
            return {"form_token": d.get("form_token"), "workflow_run_id": run_id,
                    "default_budget": None if default is None else str(default)}
    return None


async def collect(stream) -> list[dict]:
    """이벤트를 모으고, 시작 뒤 지난 초를 _t에 적는다."""
    t0, events = time.time(), []
    async for ev in stream:
        events.append({**json.loads(ev.decode("utf-8")[5:]), "_t": round(time.time() - t0, 3)})
    return events


def timing(events: list[dict]) -> dict:
    """한 구간(확인 카드까지, 승인 뒤)의 시간, 노드, 도구. 승인 뒤 구간에는 앞 구간의 노드가 다시 실려 온다."""
    r = parse_events(events)
    return {"wall_s": events[-1]["_t"] if events else None, "nodes": r["nodes"], "tools": r["tools"],
            "tokens": r["tokens"], "cost_usd": r["cost_usd"]}


async def one(settings, query: str, budget: str | None) -> dict:
    from curation_tools import check_report
    from webapi import dify

    base, key = settings.dify_api_base, settings.dify_api_key
    events = await collect(dify.chat_stream(base, key, query))
    cid = next((e.get("conversation_id") for e in events if e.get("conversation_id")), "")
    c = card(events)
    before = timing(events)
    if not c:
        answer = next(((e.get("data") or {}).get("outputs", {}).get("answer", "") for e in events
                       if e.get("event") == "workflow_finished"), "")
        return {"status": "no_card", "conversation_id": cid, "answer": answer, "to_card": before}
    chosen = budget or c["default_budget"] or "150"
    events = await collect(dify.approve_stream(base, key, c["form_token"], "select", c["workflow_run_id"], cid,
                                               {"budget": chosen, "weights": "1,1,1,1"}))  # 가중치 칸이 생긴 뒤 흐름은 이 칸이 없으면 400으로 거절한다 (웹 중계 서버도 같은 기본값을 넣는다)
    final = next((e for e in reversed(events) if e.get("event") == "final_message"), None)
    done = next((e for e in events if e.get("event") == "workflow_finished"), None)
    times = {"to_card": before, "after_approval": timing(events)}
    if not final or not done:
        return {"status": "no_report", "conversation_id": cid, "answer": "", "budget": chosen, **times}
    ids = check_report.run_ids(cid, settings.events_path)
    return {"status": (done.get("data") or {}).get("status"), "conversation_id": cid, "budget": chosen,
            "answer": final["answer"], "usage": final.get("usage"), **times,
            "check": check_report.check(final["answer"], ids, settings.runs_root)}


def large_numbers(answer: str) -> int:
    """대조 도구가 실제로 검사하는 숫자(절댓값 10 초과)의 수."""
    from curation_tools.check_report import NUM, report_body

    return sum(abs(float(m.replace(",", ""))) > 10 for m in NUM.findall(report_body(answer)))


def recheck(rows: list[dict], events_path: Path, runs_root: Path) -> list[dict]:
    """저장된 답을 지금의 대조 도구로 다시 검사한다 (Dify를 부르지 않는다)."""
    from curation_tools import check_report

    for r in rows:
        if r.get("check"):
            ids = check_report.run_ids(r["conversation_id"], events_path)
            r["check"] = check_report.check(r["answer"], ids, runs_root)
    return rows


def summarize(rows: list[dict]) -> dict:
    checked = [r for r in rows if r.get("check") and r["check"]["numbers"]]
    numbers = sum(r["check"]["numbers"] for r in checked)
    bad = sum(len(r["check"]["unmatched"]) for r in checked)
    large = sum(large_numbers(r.get("answer", "")) for r in checked)
    return {"requests": len(rows), "reports_checked": len(checked),
            "numbers": numbers, "unmatched": bad, "unmatched_ratio": round(bad / numbers, 4) if numbers else None,
            "numbers_over_10": large, "unmatched_ratio_over_10": round(bad / large, 4) if large else None,
            "reports_with_unmatched": sum(bool(r["check"]["unmatched"]) for r in checked),
            "not_checked": [r["id"] for r in rows if r not in checked]}


async def run(name: str, again: bool = False) -> None:
    from webapi.config import load

    settings = load()
    out = RESULTS / name
    out.mkdir(parents=True, exist_ok=True)
    path = out / "reports.jsonl"
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
    if again:
        rows = recheck(rows, settings.events_path, settings.runs_root)
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + chr(10) for r in rows), encoding="utf-8")
    done = {r["id"] for r in rows}
    for rid, query, budget in REQUESTS:
        if rid in done:
            continue
        try:
            res = await one(settings, query, budget)
        except Exception as ex:  # 한 건의 접속 오류로 전체가 멈추지 않게 한다
            res = {"status": "error", "answer": "", "error": f"{type(ex).__name__}: {ex}"}
        row = {"id": rid, "query": query, "at": dt.datetime.now().isoformat(timespec="seconds"), **res}
        rows.append(row)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        c = row.get("check") or {}
        print(rid, row["status"], "budget", row.get("budget"), "numbers", c.get("numbers"), "unmatched", c.get("unmatched"),
              flush=True)
    summary = summarize(rows)
    (out / "reports_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--run", required=True)
    p.add_argument("--recheck", action="store_true", help="저장된 답을 다시 대조한 뒤 요약")
    a = p.parse_args()
    asyncio.run(run(a.run, a.recheck))


if __name__ == "__main__":
    main()
