"""지난 실험 기록 (curation_tools/history.py): 사본만 읽고, 없는 것은 없다고 말한다."""
import json

import pytest

from curation_tools import history as H

DOC = {"rows": []}


@pytest.fixture
def snap(tmp_path):
    path = tmp_path / "index.json"
    path.write_text(json.dumps({"pages": {"robopick/can-mh": {
        "experiments": ["robopick/exp-09-budget135", "robopick/exp-16-kit-judge", "robopick/exp-99-new"],
        "history": [{"date": "2026-10-13", "page": "robopick/exp-09-budget135", "file": None}], "read_at": "2026-12-07T00:00:00"},
        "robopick/lift-mh": {"experiments": [], "history": [], "read_at": "2026-12-07T00:00:00"}}}), encoding="utf-8")
    return path


def test_items_are_newest_first_and_unknown_pages_keep_their_name(snap):
    h = H.history("can_mh", snap)
    assert h["status"] == "ok"
    assert [(x["date"], x["title"]) for x in h["items"]] == [
        ("2026-10-17", "학습 키트와 결과 판정 확인"), ("2026-10-13", "Can 135개 학습 실험"), ("", "exp-99-new")]


def test_no_record_and_no_snapshot_are_different(snap, tmp_path):
    assert H.history("my_robot_data", snap)["status"] == "none"
    assert H.history("lift_mh", snap)["status"] == "none"
    assert H.history("square_mh", snap)["status"] == "unavailable"
    assert H.history("can_mh", tmp_path / "missing.json")["status"] == "unavailable"


@pytest.mark.parametrize("q, name", [("Can으로 지난 실험 뭐 했어?", "can_mh"), ("캔 실험 기록 보여줘", "can_mh"),
                                     ("Transport 데이터로 해 본 실험 있어?", "transport_mh"), ("LeRobot 실험 이력", "lerobot_samples"),
                                     ("지난 실험 알려줘", None), ("canvas 실험 기록", None)])
def test_dataset_is_found_in_the_question(q, name):
    assert H.find_dataset(q) == name


def test_answer_lists_records_without_success_rates(snap):
    md = H.answer_md("Can 지난 실험", snap, DOC)
    assert "기록 3건" in md and "Can 135개 학습 실험" in md and "%" not in md and H.NOTE in md
    assert "데이터 이름" in H.answer_md("지난 실험 알려줘", snap, DOC)
    assert H.answer_md("Lift 지난 실험", snap, DOC) == H.NO_RECORD
