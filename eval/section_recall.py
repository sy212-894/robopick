"""검색 근거에 정답의 근거 절이 들어왔는지 센다. 판사 모델이 없어 비용이 없고, 같은 입력이면 같은 값이다.

실행 (curation-agent 폴더):
  python -m eval.section_recall --run after
  python -m eval.section_recall --run holdout2-before --questions eval/holdout2.jsonl
결과: eval/results/<run>/section_recall.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
QUESTIONS = REPO / "eval" / "questions.jsonl"
RESULTS = REPO / "eval" / "results"


def found(evidence: dict, contexts: list[dict]) -> bool:
    """검색 조각은 첫 줄이 절 제목이다."""
    return any(c["doc"] == evidence["doc"] and c["content"].split("\n", 1)[0].strip() == evidence["section"]
               for c in contexts)


def measure(questions: list[dict], answers: list[dict]) -> dict:
    latest = {r["id"]: r for r in answers if r["rep"] == 1}
    items = []
    for q in questions:
        if not q["answerable"] or q["id"] not in latest:
            continue
        missing = [f"{e['doc']} / {e['section']}" for e in q["evidence"] if not found(e, latest[q["id"]]["contexts"])]
        items.append({"id": q["id"], "need": len(q["evidence"]), "got": len(q["evidence"]) - len(missing),
                      "missing": missing, "contexts": len(latest[q["id"]]["contexts"])})
    return {"questions": len(items), "complete": sum(not x["missing"] for x in items),
            "sections_got": sum(x["got"] for x in items), "sections_need": sum(x["need"] for x in items),
            "mean_contexts": round(sum(x["contexts"] for x in items) / len(items), 2) if items else 0,
            "items": items}


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--run", required=True)
    p.add_argument("--questions", type=Path, default=QUESTIONS)
    a = p.parse_args()
    out = measure(_jsonl(a.questions), _jsonl(RESULTS / a.run / "answers.jsonl"))
    (RESULTS / a.run / "section_recall.json").write_text(json.dumps(out, ensure_ascii=False, indent=1),
                                                        encoding="utf-8")
    print(f"절 {out['sections_got']}/{out['sections_need']}, 전부 가져온 문항 {out['complete']}/{out['questions']}, "
          f"문항당 조각 {out['mean_contexts']}")
    for x in out["items"]:
        if x["missing"]:
            print(" ", x["id"], x["missing"])


if __name__ == "__main__":
    main()
