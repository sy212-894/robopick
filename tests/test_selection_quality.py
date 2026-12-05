"""A5 선별 품질 지표와 판정 (analysis/selection_quality.py). 데이터 파일 없이 만든 시범으로 돈다."""
import pytest

from analysis import selection_quality as Q


def demos(informative=True):
    out = []
    for i in range(60):
        q = ("better", "okay", "worse")[i % 3]
        base = {"better": 100, "okay": 200, "worse": 300}[q] if informative else 100 + (i * 37) % 61
        out.append({"id": f"demo_{i}", "split": "train", "quality": q, "condition": f"c{i % 4}", "length": base + i % 5,
                    "idle_ratio": base / 1000, "path_length": base / 100, "gripper_switches": base // 50,
                    "init_x": 0.0, "init_y": 0.0})
    return out


def test_metrics_definition():
    pool = demos()
    m = Q.metrics(pool, ["demo_0", "demo_3", "demo_2"])  # better 2, worse 1
    assert m == {"skilled_rate": 2 / 3, "unskilled_excluded": 19 / 20}


def test_verdict_needs_labels_to_agree_with_signals():
    assert Q.judge(demos(), 20)["verdict"] == "무작위보다 숙련 시범을 더 고름"
    assert Q.judge(demos(informative=False), 20)["verdict"] == "판정 기준 미달"


def test_no_labels_is_an_error():
    pool = [{**d, "quality": None} for d in demos()]
    with pytest.raises(ValueError):
        Q.metrics(pool, ["demo_0"])
