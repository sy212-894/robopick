"""지난 학습 실험의 개수별 결과: 웹의 개수 확인 카드와 "지난 실험" 질문에 보여 준다.

- 수치, 판정, 추천 개수는 근거표(results/evidence.json)의 것만 쓴다
- 실험 날짜는 gbrain에서 읽어 둔 사본(research.SNAPSHOT)의 이력에서 가져온다. 사본이 없으면 날짜만 빈다.
  gbrain을 바로 부르지 않아 데이터베이스 잠금이나 지연이 없다. 사본 새로 만들기: python -m curation_tools.research --refresh
- 진단·점검처럼 학습 결과가 없는 작업은 담지 않는다
"""
from __future__ import annotations

import re
from pathlib import Path

from curation_tools import evidence as E
from curation_tools import research as RS

NAMES = {"can_mh": "Can", "square_mh": "Square", "lift_mh": "Lift", "transport_mh": "Transport",
         "libero_drawer": "LIBERO 서랍 닫기", "lerobot_samples": "LeRobot 표본"}
ALIASES = {"can_mh": r"(?<![a-z])can(?![a-z])|캔", "square_mh": r"square|스퀘어", "lift_mh": r"lift|리프트",
           "transport_mh": r"transport|트랜스포트", "libero_drawer": r"libero|리베로", "lerobot_samples": r"lerobot|르로봇"}
# 근거표의 행 → 그 실험을 적은 gbrain 페이지. 근거표에 새 행이 생기면 여기에 더한다
PAGE_OF = {("can_mh", 60): "robopick/exp-12-budget60", ("can_mh", 135): "robopick/exp-09-budget135",
           ("can_mh", 150): "robopick/exp-05-train-evaluate", ("square_mh", 150): "robopick/exp-26-evidence",
           ("lift_mh", 150): "robopick/exp-26-evidence"}
NO_RECORD = "이 데이터로 학습한 실험이 없습니다. 학습 키트의 비교 노트북으로 직접 확인할 수 있습니다."


def _dates(dataset: str, snapshot: Path) -> dict[str, str]:
    page = RS._load_snapshot(snapshot)["pages"].get(RS.PAGES[dataset]) or {}
    dates: dict[str, str] = {}
    for h in page.get("history") or []:
        if h.get("page") and h.get("date"):
            dates[h["page"]] = max(h["date"], dates.get(h["page"], ""))
    return dates


def _rate(row: dict, role: str) -> float | None:
    return (row.get("rates") or {}).get(role, {}).get("rate")


def history(dataset: str, snapshot: Path | None = None, doc: dict | None = None) -> dict:
    """데이터 하나의 개수별 학습 결과. status: ok(결과 있음) / none(학습한 실험 없음)."""
    base = {"dataset": dataset, "label": NAMES.get(dataset, dataset), "rows": [], "recommend": None, "notices": []}
    doc = doc or E.load()
    found = sorted((r for r in doc["rows"] if r["dataset"] == dataset), key=lambda r: r["budget"]) if dataset in NAMES else []
    if not found:
        return {**base, "status": "none"}
    dates = _dates(dataset, snapshot or RS.SNAPSHOT)
    rows = []
    for r in found:
        gain = r.get("gain_vs_random") or {}
        rows.append({"budget": r["budget"], "date": dates.get(PAGE_OF.get((dataset, r["budget"]), "")),
                     "curated": _rate(r, "curated"), "random": _rate(r, "random"), "full": _rate(r, "train"),
                     "diff": gain.get("diff"), "differs": str(gain.get("verdict", "")).startswith("차이 있음")})
    return {**base, "status": "ok", "rows": rows, "recommend": E.recommend(dataset, doc)["budget"],
            "notices": [r["notice"] for r in found if r.get("notice")]}


def find_dataset(query: str) -> str | None:
    q = (query or "").lower()
    return next((name for name, pattern in ALIASES.items() if re.search(pattern, q)), None)


def _pct(x: float | None) -> str:
    return "-" if x is None else f"{x * 100:.1f}%"


def answer_md(query: str, snapshot: Path | None = None, doc: dict | None = None) -> str:
    """"지난 실험" 질문의 답. LLM을 거치지 않는다."""
    dataset = find_dataset(query)
    if not dataset:
        return ("어느 데이터의 실험을 볼지 데이터 이름을 함께 적어 주세요: " + ", ".join(NAMES.values())
                + "\n\n예: \"Can으로 지난 실험 뭐 했어?\"")
    h = history(dataset, snapshot, doc)
    if h["status"] == "none":
        return NO_RECORD
    lines = [f"## {h['label']} 데이터의 개수별 학습 결과 (성공률)", "",
             "| 고른 개수 | 선별 | 무작위 | 전체 데이터 | 선별 − 무작위 | 실험 날짜 |", "|---|---|---|---|---|---|"]
    for x in h["rows"]:
        diff = "-" if x["diff"] is None else f"{x['diff'] * 100:+.1f}%p ({'차이 있음' if x['differs'] else '구분 불가'})"
        lines.append(f"| {x['budget']}개 | {_pct(x['curated'])} | {_pct(x['random'])} | {_pct(x['full'])} | {diff} | {x['date'] or '-'} |")
    lines += ["", f"추천 개수: {h['recommend']}개" if h["recommend"] else "추천할 개수는 확인되지 않았습니다."]
    lines += [f"\n{n}." for n in h["notices"]]
    return "\n".join(lines)
