"""선별 보고 대조 도구(eval/check_reports.py)의 카드 읽기와 합계 검사. Dify 없이 돈다."""
import json

from eval import check_reports as C
from eval import summarize_runs as M


def test_requests_are_20_and_unique():
    ids = [r[0] for r in C.REQUESTS]
    assert len(ids) == 20 and len(set(ids)) == 20


def test_card_reads_token_and_default():
    events = [{"event": "workflow_started", "workflow_run_id": "w1"},
              {"event": "human_input_required",
               "data": {"form_token": "t", "resolved_default_values": {"budget": 135}}}]
    assert C.card(events) == {"form_token": "t", "workflow_run_id": "w1", "default_budget": "135"}
    assert C.card(events[:1]) is None


def test_summary_counts_only_checked_reports():
    rows = [{"id": "a", "check": {"numbers": 8, "unmatched": ["12"]}},
            {"id": "b", "check": {"numbers": 2, "unmatched": []}},
            {"id": "c", "status": "no_card", "answer": "x"}]
    s = C.summarize(rows)
    assert (s["requests"], s["reports_checked"], s["numbers"], s["unmatched"]) == (3, 2, 10, 1)
    assert (s["unmatched_ratio"], s["reports_with_unmatched"], s["not_checked"]) == (0.1, 1, ["c"])


def test_selection_cost_keeps_first_phase_tokens(tmp_path, monkeypatch):
    node = {"title": "에이전트", "type": "agent", "sec": 40.0, "tokens": 1000, "cost_usd": 0.001}
    replay = {**node, "tokens": None, "cost_usd": None}
    last = {"title": "보고", "type": "llm", "sec": 1.0, "tokens": 200, "cost_usd": 0.0002}
    row = {"id": "R01", "conversation_id": "c", "to_card": {"nodes": [node], "wall_s": 41.0},
           "after_approval": {"nodes": [replay, last], "wall_s": 4.0}}
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "reports.jsonl").write_text(json.dumps(row), encoding="utf-8")
    monkeypatch.setattr(M, "RESULTS", tmp_path)
    text = M.build("x", events=tmp_path / "none.jsonl")
    assert "토큰 평균: 1200" in text and "$0.00120" in text
