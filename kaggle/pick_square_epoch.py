"""B1b 파일럿 결과에서 본 실험 학습 길이 E를 고른다 (specs/01_baseline/judgement_rules.md의 순서 그대로).

사용: python kaggle/pick_square_epoch.py results_pilot_<지문>.json
"""
import json
import sys
from pathlib import Path

FIRST = 0.5      # 이 이상이 처음 나온 epoch
FALLBACK = 0.4   # 없으면 가장 높은 epoch, 단 이 이상일 때만


def pick(doc: dict) -> int | None:
    """train 묶음의 성공률만 본다. None이면 B1b 중단."""
    if doc.get("mode") != "pilot":
        raise ValueError("파일럿 결과가 아니다")
    run = next((r for r in doc["runs"].values() if r["set"] == "train"), None)
    want = sorted(int(e) for e in doc["eval_n"])
    if run is None or sorted(int(e) for e in run["by_epoch"]) != want:
        raise ValueError("train 묶음의 모든 epoch 결과가 아직 없다")
    rate = {int(e): r["success"] / r["rollouts"] for e, r in run["by_epoch"].items()}
    for e in want:
        if rate[e] >= FIRST:
            return e
    best = max(want, key=lambda e: (rate[e], -e))
    return best if rate[best] >= FALLBACK else None


if __name__ == "__main__":
    e = pick(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    print("E =", e if e else "없음 (B1b 중단, B1이 주 판정)")
