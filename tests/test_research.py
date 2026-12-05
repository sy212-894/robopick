"""리서처의 근거 JSON (specs/07_memory 7-2). gbrain은 가짜로 바꿔 확인한다."""
import json

import pytest

from curation_tools import evidence as E
from curation_tools import research as R


def fake(args):
    if args[0] == "graph-query":
        return f"[depth 0] {args[1]}\n  <-tests_dataset-- robopick/exp-20-rule-check (depth 1)\n  <-tests_dataset-- robopick/exp-06-square (depth 1)\n"
    return json.dumps([{"date": "2026-12-05T00:00:00.000Z", "source": "[규칙 점검](robopick/exp-20-rule-check)",
                        "summary": "순위 상관 -0.999 (출처 results/rule_check_b6.json)"}], ensure_ascii=False)


def busy(args):
    raise R.GbrainUnavailable("다른 프로그램이 gbrain을 사용 중")


@pytest.mark.parametrize("name", list(R.PAGES))
def test_numbers_come_only_from_the_table(name, tmp_path):
    doc = E.load()
    r = R.research(name, run=fake, snapshot=tmp_path / "s.json")
    table = [x for x in doc["rows"] if x["dataset"] == name]
    assert [x["rates"] for x in r["evidence"]["rows"]] == [x["rates"] for x in sorted(table, key=lambda x: x["budget"])]
    assert r["evidence"]["recommend"]["budget"] == E.recommend(name, doc)["budget"]
    if not table:
        assert r["evidence"]["status"] == "근거 없음" and r["gaps"]
    assert "-0.999" not in json.dumps(r, ensure_ascii=False)  # gbrain 글의 숫자는 옮기지 않는다
    assert r["sources"]["history"] == [{"date": "2026-12-05", "page": "robopick/exp-20-rule-check", "file": "results/rule_check_b6.json"}]


def test_busy_uses_snapshot_then_says_unchecked(tmp_path):
    snap = tmp_path / "s.json"
    none = R.research("transport_mh", run=busy, snapshot=snap)
    assert none["sources"]["status"] == "출처 점검 불가" and any("출처를 확인하지 못했다" in g for g in none["gaps"])
    assert none["evidence"]["status"] == "근거 없음"
    can = R.research("can_mh", run=busy, snapshot=snap)
    assert can["evidence"]["rows"]                           # 수치는 그대로 낸다
    R.research("transport_mh", run=fake, snapshot=snap)
    copy = R.research("transport_mh", run=busy, snapshot=snap)
    assert copy["sources"]["status"] == "사본" and "읽어 둔 사본" in copy["sources"]["note"]
    assert copy["sources"]["experiments"] == ["robopick/exp-06-square", "robopick/exp-20-rule-check"]


def test_unknown_dataset_rejected(tmp_path):
    with pytest.raises(ValueError, match="가능한 이름"):
        R.research("../x", run=fake, snapshot=tmp_path / "s.json")
