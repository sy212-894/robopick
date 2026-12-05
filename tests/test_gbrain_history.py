"""gbrain 이력 줄이 결과 파일의 값과 같고, 줄마다 날짜와 출처가 있는지 확인한다 (specs/06_evidence)."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "gbrain"))
from build_history import history  # noqa: E402


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def test_every_line_has_date_and_existing_source():
    for page, lines in history().items():
        assert lines, page
        for line in lines:
            m = re.fullmatch(r"- \*\*(\d{4}-\d{2}-\d{2})\*\* \| \[[^\]]+\]\(robopick/exp-[\w-]+\) — .+ \(출처 ([\w./-]+)\)", line)
            assert m, line
            assert (ROOT / m.group(2)).is_file(), m.group(2)


def test_numbers_match_result_files():
    h = history()
    b6 = load("results/rule_check_b6.json")
    assert f"{b6['single_arm']['Can']['score_spearman']:.3f}" in "".join(h["can-mh"])
    assert f"{b6['transport']['two_arms']['score_spearman']:.3f}" in "".join(h["transport-mh"])
    q = load("results/selection_quality/square_mh.json")["results"][0]["metrics"]["skilled_rate"]
    assert f"숙련 선택률 {q['ours']:.3f}" in "".join(h["square-mh"])
    row = next(r for r in load("results/evidence.json")["rows"] if r["dataset"] == "square_mh" and r["budget"] == 150)
    assert row["previous"]
    b1 = "".join(h["square-mh"])
    assert "선별 150개 110/300, 무작위 150개 97/300, 전체 127/300" in b1 and "+4.3%p 구분 불가" in b1
    assert "선별 150개 287/300, 무작위 150개 234/300, 전체 162/300 (160 epoch" in "".join(h["lift-mh"])
    runs = load("results/lift_mh_0a5014514363053b_confirm_kaggle.json")["runs"]
    lift = "".join(h["lift-mh"])
    assert f"선별 150개 {runs['curated_150|seed1']['success']}/30" in lift and "구분 불가" in lift
    assert f"{load('results/libero_sample.json')['duplicate_pairs']}쌍" in h["libero-drawer"][0]
    assert len(h["lerobot-samples"]) == len(load("results/lerobot_samples.json"))
    ev = load("eval/results/after2/summary_all.json")["metrics"]
    assert f"충실도 {ev['faithfulness']['mean']:.3f}" in h["robopick"][0]


def test_links_table_targets_known_pages():
    links = load("gbrain/links.json")["links"]
    assert len({(x["from"], x["to"], x["type"]) for x in links}) == len(links)
    assert {x["type"] for x in links} == {"tests_dataset", "uses_method", "supersedes"}
    assert [x["to"] for x in links if x["type"] == "supersedes"] == ["robopick/exp-06-square"]
