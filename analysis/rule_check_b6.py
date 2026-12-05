"""B6: 두 팔·긴 작업(Transport)을 포함한 선별 규칙 점검 표 (specs/05_formats/requirements.md "5-1").

학습하지 않는다. 품질 점수(선별과 같은 계산)가 숙련도 라벨과 맞는지 본다. 라벨은 선별에 쓰지 않는다.
계산 방법은 Transport 결과를 보기 전에 커밋한다.

사용 (curation-agent 폴더, conda env curation):
  python -m analysis.rule_check_b6 C:/curation-data/raw
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import h5py
import numpy as np

from curation_tools import rule_check as R
from curation_tools import select_demos as S
from curation_tools.analyze import IDLE_THRESHOLD_M, analyze

RESULTS = Path(__file__).resolve().parent.parent / "results" / "rule_check_b6.json"
PAIR_LEVEL = {"better": 4, "okay_better": 3, "okay": 2, "worse_better": 2, "worse_okay": 1, "worse": 0}
SINGLE = {"Can": "can_mh_low_dim.hdf5", "Square": "square_mh_low_dim.hdf5", "Lift": "lift_mh_low_dim.hdf5"}
TRANSPORT = "transport_mh/transport_mh_low_dim.hdf5"


def two_arm_features(demo: h5py.Group) -> dict:
    """두 팔의 신호: 이동은 합, 멈춤은 두 팔이 모두 멈춘 프레임, 그리퍼 전환은 합."""
    steps = [np.linalg.norm(np.diff(demo["obs"][f"robot{i}_eef_pos"][()], axis=0), axis=1) for i in (0, 1)]
    actions = demo["actions"][()]
    if actions.shape[1] != 14:
        raise ValueError(f"두 팔 데이터(행동 14차원)가 아니다: {actions.shape[1]}차원")
    switches = 0
    for col in (6, 13):
        grip = np.sign(actions[:, col])
        switches += int((np.diff(grip[grip != 0]) != 0).sum())
    return {"length": int(demo.attrs["num_samples"]), "path_length": float(steps[0].sum() + steps[1].sum()),
            "idle_ratio": float(((steps[0] < IDLE_THRESHOLD_M) & (steps[1] < IDLE_THRESHOLD_M)).mean()),
            "gripper_switches": switches}


def pair_levels(f: h5py.File) -> dict[str, int]:
    out: dict[str, int] = {}
    for group, level in PAIR_LEVEL.items():
        for name in f["mask"][group][()]:
            name = name.decode()
            if name in out:
                raise ValueError(f"{name}이(가) 라벨 묶음 두 곳에 있다")
            out[name] = level
    return out


def judge(pool: list[dict], levels: dict[str, int], seed: int = 0) -> dict:
    """rule_check와 같은 판정: 품질 점수(낮을수록 좋음)와 숙련도의 순위 상관."""
    labeled = [d for d in pool if d["id"] in levels]
    if len(labeled) < R.MIN_LABELED or len({levels[d["id"]] for d in labeled}) < 2:
        return {"verdict": "점검 불가", "n_labeled": len(labeled)}
    rng = np.random.default_rng(seed)
    scores = S.quality_scores(pool)
    y = np.array([levels[d["id"]] for d in labeled], float)
    rho, ci = R._corr_ci(np.array([scores[d["id"]] for d in labeled]), y, rng)
    signals = {}
    for s in S.SCORE_SIGNALS:
        r, c = R._corr_ci(np.array([d[s] for d in labeled], float), y, rng)
        signals[s] = {"spearman": r, "ci95": c, "verdict": R._verdict(c)}
    return {"verdict": R._verdict(ci), "n_labeled": len(labeled), "score_spearman": rho, "ci95": ci, "signals": signals}


def transport(path: Path) -> dict:
    first = analyze(path)["demos"]  # 지금 도구의 계산 (첫 번째 팔만)
    with h5py.File(path, "r") as f:
        levels = pair_levels(f)
        both = [{**d, **two_arm_features(f["data"][d["id"]])} for d in first]
    return {"two_arms": judge(S.candidates(both), levels), "first_arm_only": judge(S.candidates(first), levels)}


def single(path: Path) -> dict:
    rc = R.check(analyze(path)["demos"])
    return {k: rc.get(k) for k in ("verdict", "n_labeled", "score_spearman", "ci95")}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("raw", type=Path)
    a = p.parse_args()
    out = {"at": dt.datetime.now().isoformat(timespec="seconds"), "rule": R.RULE, "pair_levels": PAIR_LEVEL,
           "seen_before": "Can, Square, Lift의 점검 결과. Transport는 라벨 묶음 이름·개수와 첫 번째 팔의 A5 선택률",
           "single_arm": {name: single(a.raw / f) for name, f in SINGLE.items()},
           "transport": transport(a.raw / TRANSPORT)}
    RESULTS.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for name, r in out["single_arm"].items():
        print(name, r)
    for name, r in out["transport"].items():
        print("Transport", name, {k: v for k, v in r.items() if k != "signals"})


if __name__ == "__main__":
    main()
