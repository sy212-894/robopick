"""지난 학습 실험의 개수별 결과 (curation_tools/history.py): 수치는 근거표, 날짜만 gbrain 사본."""
import json

import pytest

from curation_tools import history as H


def _row(budget, diff, verdict):
    rate = lambda v: {"rate": v}
    return {"dataset": "can_mh", "budget": budget, "experiment": "x", "rates": {"curated": rate(0.8), "random": rate(0.6), "train": rate(0.7)},
            "gain_vs_random": {"diff": diff, "ci95": [0, 1], "verdict": verdict},
            "drop_vs_full": {"diff": 0, "ci95": [0, 0], "verdict": "구분 불가", "confirmed": False}}


DOC = {"rows": [_row(135, 0.053, "구분 불가"), _row(60, 0.21, "차이 있음 (우리)")]}


@pytest.fixture
def snap(tmp_path):
    path = tmp_path / "index.json"
    path.write_text(json.dumps({"pages": {"robopick/can-mh": {
        "experiments": [], "history": [{"date": "2026-10-13", "page": "robopick/exp-09-budget135", "file": None}],
        "read_at": "2026-12-07T00:00:00"}}}), encoding="utf-8")
    return path


def test_rows_are_by_budget_with_gbrain_dates(snap):
    h = H.history("can_mh", snap, DOC)
    assert h["status"] == "ok"
    assert [(x["budget"], x["date"], x["differs"]) for x in h["rows"]] == [(60, None, True), (135, "2026-10-13", False)]


def test_missing_snapshot_keeps_results(tmp_path):
    h = H.history("can_mh", tmp_path / "missing.json", DOC)
    assert h["status"] == "ok" and all(x["date"] is None for x in h["rows"])


@pytest.mark.parametrize("name", ["transport_mh", "libero_drawer", "my_robot_data"])
def test_datasets_without_training_say_none(name, snap):
    assert H.history(name, snap, DOC)["status"] == "none"


@pytest.mark.parametrize("q, name", [("Can으로 지난 실험 뭐 했어?", "can_mh"), ("캔 실험 기록 보여줘", "can_mh"),
                                     ("Transport 데이터로 해 본 실험 있어?", "transport_mh"), ("LeRobot 실험 이력", "lerobot_samples"),
                                     ("지난 실험 알려줘", None), ("canvas 실험 기록", None)])
def test_dataset_is_found_in_the_question(q, name):
    assert H.find_dataset(q) == name


def test_answer_shows_results_and_marks_indistinct_differences(snap):
    md = H.answer_md("Can 지난 실험", snap, DOC)
    assert "| 135개 | 80.0% | 60.0% | 70.0% | +5.3%p (구분 불가) | 2026-10-13 |" in md
    assert "+21.0%p (차이 있음)" in md and "gbrain" not in md
    assert "데이터 이름" in H.answer_md("지난 실험 알려줘", snap, DOC)
    assert H.answer_md("Transport 지난 실험", snap, DOC) == H.NO_RECORD
