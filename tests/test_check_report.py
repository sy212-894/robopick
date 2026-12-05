"""보고 숫자 대조: 근거표·키트 파일 크기·추천 개수를 원본으로 읽고, 다른 데이터의 값은 허용하지 않는다."""
import json

from curation_tools import check_report as C
from curation_tools import evidence as E


def make_run(root):
    d = root / "R-1"
    (d / "kit").mkdir(parents=True)
    (d / "analysis.json").write_text(json.dumps({"dataset": {"name": "can_mh"}, "n": 270}), encoding="utf-8")
    (d / "kit" / "kit.json").write_text(json.dumps({"data_file": {"size_mb": 112.8}}), encoding="utf-8")


def test_evidence_and_kit_numbers_are_sources(tmp_path):
    make_run(tmp_path)
    row = E.recommend("can_mh")["row"]
    full = f"{row['rates']['train']['rate']:.0%}"
    gain = f"{row['gain_vs_random']['diff'] * 100:+.1f}%p"
    r = C.check(f"후보 270개, 추천 {row['budget']}개, 파일 112.8MB, 전체 {full}, 차이 {gain}", ["R-1"], tmp_path)
    assert r["unmatched"] == [] and r["checked"] >= 4


def test_made_up_and_other_dataset_numbers_are_caught(tmp_path):
    make_run(tmp_path)
    assert C.check("성공률 99%, 파일 123.3MB", ["R-1"], tmp_path)["unmatched"] == ["99", "123.3"]


def test_footer():
    assert "모두 원본" in C.footer({"run_ids": ["R-1"], "checked": 3, "unmatched": []})
    assert "99" in C.footer({"run_ids": ["R-1"], "checked": 3, "unmatched": ["99", "99"]})
    assert "대조하지 못" in C.footer({"run_ids": [], "checked": 0, "unmatched": []})


def test_footer_is_not_checked_again(tmp_path):
    answer = "본문" + chr(10) * 2 + C.footer({"run_ids": ["r"], "checked": 41, "unmatched": []})
    result = C.check(answer, [], tmp_path)
    assert result["numbers"] == 0 and result["unmatched"] == []
