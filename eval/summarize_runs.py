"""저장한 기록에서 지연과 비용 요약표를 만든다 (A6).

실행: python -m eval.summarize_runs --run baseline   (answers.jsonl, 있으면 reports.jsonl)
결과: eval/results/<run>/latency_cost.md
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
EVENTS = Path("C:/curation-data/logs/events.jsonl")  # 도구 서버 실행 기록 (이 컴퓨터에만 있다)


def _read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if path.exists() else []


def spread(values: list) -> str:
    v = sorted(x for x in values if x is not None)
    if not v:
        return "미집계"
    return f"{statistics.median(v):.1f} / {v[int(0.9 * (len(v) - 1))]:.1f} / {v[-1]:.1f}"


def node_table(requests: list[list[dict]]) -> list[str]:
    """요청마다의 노드 목록에서 노드별 평균 시간과, 전체 노드 시간에서 차지하는 비율."""
    sec, cnt = {}, {}
    for nodes in requests:
        for n in nodes:
            sec[n["title"]] = sec.get(n["title"], 0) + n["sec"]
            cnt[n["title"]] = cnt.get(n["title"], 0) + 1
    total = sum(sec.values()) or 1
    rows = ["| 노드 | 실행 횟수 | 평균 초 | 노드 시간 합에서 비율 |", "|---|---|---|---|"]
    for t in sorted(sec, key=sec.get, reverse=True)[:8]:
        rows.append(f"| {t} | {cnt[t]} | {sec[t] / cnt[t]:.2f} | {100 * sec[t] / total:.0f}% |")
    return rows


def tool_table(sessions: set[str], events: Path) -> list[str]:
    """도구 서버 기록에서 도구별 실행 시간 (에이전트 노드 시간 안에 들어 있는 시간을 나눠 본다)."""
    if not events.exists():
        return ["도구별 시간: 미집계 (도구 서버 기록 없음)"]
    sec = {}
    for e in _read(events):
        if e.get("session_id") in sessions and e.get("event") == "tool_end":
            sec.setdefault(e["tool"], []).append(e["duration_sec"])
    rows = ["| 도구 | 실행 횟수 | 시간 중앙값 | 최대 |", "|---|---|---|---|"]
    for t in sorted(sec, key=lambda k: sum(sec[k]), reverse=True):
        rows.append(f"| {t} | {len(sec[t])} | {statistics.median(sec[t]):.2f} | {max(sec[t]):.2f} |")
    return rows


def build(run: str, events: Path = EVENTS) -> str:
    answers = [r for r in _read(RESULTS / run / "answers.jsonl") if r["rep"] == 1]
    out = [f"# 지연과 비용: {run}", "", "시간은 초, '중앙값 / 하위 90% 지점 / 최대'. 비용은 Dify가 돌려준 LLM 사용량(임베딩, 리랭커 미집계).", ""]
    if answers:
        rag = [r for r in answers if any(n["type"] == "agent" for n in r["nodes"])]
        costs = [r["cost_usd"] for r in rag if r["cost_usd"] is not None]
        tokens = [r["tokens"] for r in rag if r["tokens"] is not None]
        out += [f"## 질문 응답 {len(answers)}건 (그중 에이전트까지 간 것 {len(rag)}건)", "",
                f"- 전체 시간: {spread([r['total_s'] for r in rag])}",
                f"- 첫 글자 시간: {spread([r['first_char_s'] for r in rag])}",
                f"- 요청당 토큰 평균: {statistics.fmean(tokens):.0f}" if tokens else "- 토큰: 미집계",
                f"- 요청당 비용 평균: ${statistics.fmean(costs):.5f}, 합 ${sum(costs):.4f}" if costs else "- 비용: 미집계",
                ""] + node_table([r["nodes"] for r in rag]) + [""]
    reports = [r for r in _read(RESULTS / run / "reports.jsonl") if r.get("after_approval")]
    if reports:
        nodes = []
        for r in reports:  # 승인 뒤 구간에 앞 구간 노드가 다시 실려 오므로 이름으로 한 번만 센다
            # 다시 실려 온 노드에는 토큰이 없으므로 앞 구간의 원래 기록을 남긴다
            merged = {n["title"]: n for n in r["after_approval"]["nodes"] + r["to_card"]["nodes"]}
            nodes.append(list(merged.values()))
        # 승인으로 이어진 실행은 메시지 사용량이 오지 않아서 LLM 노드의 사용량을 더한다
        tokens = [sum(n["tokens"] or 0 for n in ns) for ns in nodes]
        costs = [sum(n["cost_usd"] or 0 for n in ns) for ns in nodes]
        out += [f"## 선별 요청 {len(reports)}건 (확인 카드 승인은 스크립트가 바로 누름)", "",
                f"- 요청부터 확인 카드까지: {spread([r['to_card']['wall_s'] for r in reports])}",
                f"- 승인부터 최종 보고까지: {spread([r['after_approval']['wall_s'] for r in reports])}",
                f"- 요청당 토큰 평균: {statistics.fmean(tokens):.0f} (LLM 노드 합)",
                f"- 요청당 비용 평균: ${statistics.fmean(costs):.5f}, 합 ${sum(costs):.4f}",
                ""] + node_table(nodes) + [""] + tool_table({r["conversation_id"] for r in reports}, events) + [""]
    return "\n".join(out)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--run", required=True)
    run = p.parse_args().run
    text = build(run)
    if (RESULTS / run / "latency_notes.md").exists():
        text += chr(10) + (RESULTS / run / "latency_notes.md").read_text(encoding="utf-8")
    (RESULTS / run / "latency_cost.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
