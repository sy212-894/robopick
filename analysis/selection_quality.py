"""A5 선별 품질: 학습 없이 숙련도 라벨과 비교한다 (specs/01_baseline/judgement_rules.md "A5").

- 지표(선별 후보 train 안): 숙련 선택률 = 고른 것 중 better 비율, 미숙 제외율 = worse 중 고르지 않은 비율
- 비교: 칸 배분 없는 무작위 선별 시드 1, 2, 3 / 보조: 무작위 1000번 분포의 95% 지점
- 판정: 두 지표 모두 무작위 시드 3개보다 높고 95% 지점보다 높으면 "무작위보다 숙련 시범을 더 고름"
- 선별 방법은 도구 서버와 같은 함수(select_demos)를 그대로 쓴다. 라벨은 선별에 쓰지 않는다

사용 (curation-agent 폴더, conda env curation):
  python -m analysis.selection_quality C:/curation-data/raw/can_mh_low_dim.hdf5 --budget 60 135 150
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import h5py
import numpy as np

from curation_tools import select_demos as S
from curation_tools.analyze import analyze

RESULTS = Path(__file__).resolve().parent.parent / "results" / "selection_quality"
SEEDS = (1, 2, 3)
DIST_RUNS = 1000
DIST_SEED = 20000  # 분포용 난수는 시드 1~3과 겹치지 않게
METRICS = ("skilled_rate", "unskilled_excluded")


def metrics(pool: list[dict], ids: list[str]) -> dict:
    chosen = set(ids)
    better = sum(d.get("quality") == "better" for d in pool if d["id"] in chosen)
    worse = [d["id"] for d in pool if d.get("quality") == "worse"]
    if not worse or not any(d.get("quality") == "better" for d in pool):
        raise ValueError("숙련도 라벨(worse/better)이 없어 판정할 수 없다")
    return {"skilled_rate": better / len(chosen),
            "unskilled_excluded": sum(i not in chosen for i in worse) / len(worse)}


def pair_labels(path: Path, demos: list[dict]) -> list[dict]:
    """두 사람이 조작한 데이터(Transport)의 라벨: 둘 다 숙련인 better, 둘 다 미숙인 worse, 나머지는 mixed.
    (judgement_rules.md "추가 2026-12-05: Transport"). 도구가 읽은 라벨이 있으면 건드리지 않는다. 선별에는 쓰지 않는다."""
    if any(d.get("quality") for d in demos):
        return demos
    with h5py.File(path, "r") as f:
        mask = f["mask"] if "mask" in f else {}
        group = {q: {x.decode() for x in mask[q][()]} for q in ("better", "worse") if q in mask}
    if len(group) != 2:
        return demos
    return [{**d, "quality": next((q for q, ids in group.items() if d["id"] in ids), "mixed")} for d in demos]


def judge(demos: list[dict], budget: int) -> dict:
    pool = S.candidates(demos)
    scores = S.quality_scores(pool)
    curated, _ = S.select_curated(pool, scores, S.allocate(pool, budget))
    ours = metrics(pool, curated)
    draw = lambda seed: metrics(pool, S.random_count(pool, budget, np.random.default_rng(seed)))
    seeds = {str(s): draw(s) for s in SEEDS}
    dist = [draw(DIST_SEED + i) for i in range(DIST_RUNS)]
    detail = {}
    for m in METRICS:
        values = np.array([d[m] for d in dist])
        p95 = float(np.percentile(values, 95))
        detail[m] = {"ours": ours[m], "random_seeds": [seeds[str(s)][m] for s in SEEDS],
                     "random_mean": float(values.mean()), "random_p95": p95,
                     "share_of_random_below_ours": float((values < ours[m]).mean()),
                     "above_all_seeds": bool(all(ours[m] > seeds[str(s)][m] for s in SEEDS)),
                     "above_p95": bool(ours[m] > p95)}
    passed = all(d["above_all_seeds"] and d["above_p95"] for d in detail.values())
    return {"budget": budget, "n_candidates": len(pool), "n_selected": len(curated),
            "labels": {q: sum(d.get("quality") == q for d in pool) for q in ("worse", "okay", "better", "mixed")},
            "metrics": detail, "verdict": "무작위보다 숙련 시범을 더 고름" if passed else "판정 기준 미달"}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("dataset", type=Path)
    p.add_argument("--budget", type=int, nargs="+", default=[150])
    p.add_argument("--seen", default="", help="이 데이터에서 이미 본 것 (결과 옆에 적는다)")
    a = p.parse_args()
    res = analyze(a.dataset)
    name = res["dataset"]["name"]
    demos = pair_labels(a.dataset, res["demos"])
    out = {"dataset": name, "data_sha256": res["dataset"]["sha256"], "seen_before": a.seen,
           "at": dt.datetime.now().isoformat(timespec="seconds"),
           "results": [judge(demos, b) for b in a.budget]}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for r in out["results"]:
        m = r["metrics"]
        line = ", ".join(f"{k} {m[k]['ours']:.3f} (시드 {'/'.join(f'{v:.3f}' for v in m[k]['random_seeds'])}, 95% {m[k]['random_p95']:.3f})"
                         for k in METRICS)
        print(f"{name} {r['budget']}개: {line} -> {r['verdict']}")


if __name__ == "__main__":
    main()
