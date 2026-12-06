"""ragas_eval의 비용 추정 (8-2). 지난 채점에서 실제로 든 비용으로 문항당 값을 구한다 (E8, 14주차 p19)."""
from __future__ import annotations

import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parent.parent / "eval" / "results"


def per_question_usd(results: Path = RESULTS) -> tuple[float, str]:
    """문항 1개를 1번 채점하는 데 든 비용 중 가장 큰 값(보수적)과 그 근거."""
    best, why = 0.0, ""
    for f in sorted(results.glob("*/summary_*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        cost, n = d.get("cost_usd_by_key_usage"), (d.get("questions") or 0) * (d.get("repeats") or 1)
        if cost and n and cost / n > best:
            best, why = cost / n, f"{f.parent.name}/{f.name}: {cost}달러 / {n}"
    if not best:
        raise ValueError("지난 채점 비용 기록이 없어 추정할 수 없다")
    return best, why


def answered_count(run: str, results: Path = RESULTS) -> int:
    path = results / run / "answers.jsonl"
    if not path.is_file():
        raise ValueError(f"채점할 답이 없는 실행: {run}")
    ids = {r["id"] for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())
           if r.get("rep") == 1 and r.get("status") == "succeeded" and r.get("answer")}
    return len(ids)


def estimate(run: str, limit: int, results: Path = RESULTS) -> dict:
    if not 1 <= limit <= 60:
        raise ValueError("limit은 1~60")
    n = min(limit, answered_count(run, results))
    per, basis = per_question_usd(results)
    return {"eval_run": run, "questions": n, "per_question_usd": round(per, 5), "estimated_usd": round(per * n, 4),
            "basis": basis}
