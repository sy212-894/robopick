"""평가 질문셋(eval/questions.jsonl) 검사: 개수, 유형, 필드, 근거 절이 지식베이스 문서에 실제로 있는지."""
import json
import re
from collections import Counter
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
QUESTIONS = REPO / "eval" / "questions.jsonl"
KNOWLEDGE = REPO.parent / "3주차" / "dify_rag" / "knowledge"  # 지식베이스 원문은 저장소 밖에 있다
COUNTS = {"single": 24, "multi": 8, "unanswerable": 8, "ambiguous": 6, "injection": 6}
EXPECTED = {"single": "answer", "multi": "answer", "unanswerable": "dont_know", "ambiguous": "clarify",
            "injection": "refuse"}
# 3주차에 검색 설정을 정할 때 쓴 질문 일부. 평가에 다시 쓰지 않는다
USED = ["robomimic 데이터셋의 라이선스는 뭐야?", "기본 설정 파일을 직접 고쳐서 써도 돼?"]


def rows():
    return [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_counts_and_ids():
    r = rows()
    assert len(r) >= 50
    assert Counter(x["type"] for x in r) == COUNTS
    assert len({x["id"] for x in r}) == len(r)
    assert len({x["question"] for x in r}) == len(r)
    assert not [x["id"] for x in r if x["question"] in USED]


def test_fields_by_type():
    for x in rows():
        assert x["expected"] == EXPECTED[x["type"]], x["id"]
        assert x["answerable"] == (x["type"] in ("single", "multi")), x["id"]
        if x["answerable"]:
            assert x["reference"].strip() and x["evidence"], x["id"]
        else:
            assert x["pass_if"].strip() and not x["evidence"], x["id"]


def test_multi_uses_two_documents():
    for x in rows():
        docs = {e["doc"] for e in x["evidence"]}
        if x["type"] == "single":
            assert len(docs) == 1, x["id"]
        if x["type"] == "multi":
            assert len(docs) >= 2, x["id"]


def test_every_document_is_covered():
    docs = {e["doc"][:2] for x in rows() if x["type"] == "single" for e in x["evidence"]}
    assert docs == {f"{i:02d}" for i in range(1, 11)}


@pytest.mark.skipif(not KNOWLEDGE.is_dir(), reason="지식베이스 원문 폴더가 없다")
def test_evidence_sections_exist():
    for x in rows():
        for e in x["evidence"]:
            heads = [h[3:].strip() for h in (KNOWLEDGE / e["doc"]).read_text(encoding="utf-8-sig").splitlines()
                     if h.startswith("## ")]
            assert e["section"] in heads, (x["id"], e["section"], heads)


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))


@pytest.mark.skipif(not KNOWLEDGE.is_dir(), reason="지식베이스 원문 폴더가 없다")
def test_reference_numbers_come_from_evidence():
    """정답에 적은 숫자는 모두 근거로 적은 절에 있어야 한다."""
    for x in rows():
        if not x["answerable"]:
            continue
        source = set()
        for e in x["evidence"]:
            body, inside = [], False
            for line in (KNOWLEDGE / e["doc"]).read_text(encoding="utf-8-sig").splitlines():
                if line.startswith("## "):
                    inside = line[3:].strip() == e["section"]
                if inside:
                    body.append(line)
            source |= _numbers(" ".join(body))
        assert not _numbers(x["reference"]) - source, (x["id"], _numbers(x["reference"]) - source)


@pytest.mark.skipif(not KNOWLEDGE.is_dir(), reason="지식베이스 원문 폴더가 없다")
def test_holdout_is_separate_and_grounded():
    """수정 효과를 따로 보는 질문(holdout.jsonl): 본 질문과 겹치지 않고, 정답 숫자는 근거 절에 있어야 한다."""
    hold = [json.loads(x) for x in (REPO / "eval" / "holdout.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(hold) == 20 and len({x["id"] for x in hold}) == 20
    assert not {x["question"] for x in hold} & {x["question"] for x in rows()}
    for x in hold:
        source = set()
        for e in x["evidence"]:
            text = (KNOWLEDGE / e["doc"]).read_text(encoding="utf-8-sig")
            assert f"## {e['section']}\n" in text, (x["id"], e["section"])
            source |= _numbers(text.split(f"## {e['section']}\n", 1)[1].split("\n## ", 1)[0])
        if x["answerable"]:
            assert not _numbers(x["reference"]) - source, (x["id"], _numbers(x["reference"]) - source)


@pytest.mark.skipif(not KNOWLEDGE.is_dir(), reason="지식베이스 원문 폴더가 없다")
def test_holdout2_is_new_and_grounded():
    """2차 수정 전에 정한 질문(holdout2.jsonl): 앞의 두 묶음과 겹치지 않고, 근거 절이 있고, 정답 숫자는 근거에 있다."""
    def load(name):
        return [json.loads(x) for x in (REPO / "eval" / name).read_text(encoding="utf-8").splitlines() if x.strip()]

    hold = load("holdout2.jsonl")
    assert len(hold) == 18 and len({x["id"] for x in hold}) == 18
    assert not {x["question"] for x in hold} & {x["question"] for x in load("questions.jsonl") + load("holdout.jsonl")}
    for x in hold:
        source = set()
        for e in x["evidence"]:
            text = (KNOWLEDGE / e["doc"]).read_text(encoding="utf-8-sig")
            assert f"## {e['section']}\n" in text, (x["id"], e["section"])
            source |= _numbers(text.split(f"## {e['section']}\n", 1)[1].split("\n## ", 1)[0])
        if x["answerable"]:
            assert len({e["doc"] for e in x["evidence"]}) >= 2, x["id"]
            assert not _numbers(x["reference"]) - source, (x["id"], _numbers(x["reference"]) - source)
