"""직원이 쓰면 안 되는 파일의 지문 검사 (8-3). 판정 규칙, 점수 기준(평가 질문), 근거표, 직원 도구 목록.

  python -m paperclip.guard            지문이 그대로인지 확인 (바뀌었으면 종료 코드 1)
  python -m paperclip.guard --update   사람이 고친 뒤 새 지문을 기록하고 읽기 전용으로 건다
읽기 전용 속성은 사고를 줄이는 장치이고, 지문 검사가 실제 증거다. 직원 실행 전후에 돌린다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import stat
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FINGERPRINTS = Path(__file__).with_name("protected.json")
PROTECTED = ["specs/01_baseline/judgement_rules.md", "eval/questions.jsonl", "results/evidence.json",
             "curation_tools/employees.json"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def current(repo: Path = REPO, files: list[str] = PROTECTED) -> dict[str, str]:
    return {f: sha(repo / f) for f in files}


def changed(recorded: dict[str, str], repo: Path = REPO) -> list[str]:
    now = current(repo, list(recorded))
    return [f for f, h in recorded.items() if now[f] != h]


def set_readonly(repo: Path = REPO, files: list[str] = PROTECTED, readonly: bool = True) -> None:
    for f in files:
        p = repo / f
        mode = p.stat().st_mode
        p.chmod(mode & ~stat.S_IWRITE if readonly else mode | stat.S_IWRITE)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true")
    a = ap.parse_args()
    if a.update:
        set_readonly(readonly=False)
        FINGERPRINTS.write_text(json.dumps(current(), indent=1), encoding="utf-8")
        set_readonly()
        print("지문 기록, 읽기 전용 설정:", ", ".join(PROTECTED))
        return 0
    bad = changed(json.loads(FINGERPRINTS.read_text(encoding="utf-8")))
    print("바뀐 파일:", bad) if bad else print("보호 파일 지문 그대로", len(PROTECTED), "개")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
