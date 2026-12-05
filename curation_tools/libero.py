"""LIBERO(.hdf5) 읽기: 진단과 '검증 안 된 참고 순서' (specs/05_formats/requirements.md).

추천 개수, 선별, 학습 키트는 만들지 않는다. 숙련도 라벨이 없어 순서가 맞는지 확인할 수 없고, 근거(학습 실험)도 없다.
- 참고 순서: 선별과 같은 품질 점수(길이, 멈춤 비율, 이동 거리, 그리퍼 여닫기의 순위 평균)로 전체를 줄 세운 것
- 물체 처음 위치: `states`(시뮬레이터 상태)와 `model_file`의 관절 순서에서 읽어 진단으로만 보인다

사용: python -m curation_tools.libero <파일.hdf5>
"""
from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import h5py
import numpy as np

from curation_tools.analyze import DUP_THRESHOLD_M, IDLE_THRESHOLD_M, PATH_POINTS
from curation_tools.select_demos import SCORE_SIGNALS, SIGNAL_LABELS, quality_scores

NOTICE = "검증 안 된 참고 순서입니다. 근거 없음: 이 데이터에서 순서가 맞는지 확인할 라벨이 없고, 학습 실험도 없습니다"
REQUIRED = ("actions", "obs/ee_pos")
JOINT_SIZE = {"free": (7, 6), "ball": (4, 3), "hinge": (1, 1), "slide": (1, 1)}  # (qpos, qvel) 칸 수


def is_libero(path: Path) -> bool:
    try:
        with h5py.File(path, "r") as f:
            env = str(f["data"].attrs.get("env_args", ""))
            return "libero" in env.lower()
    except (OSError, KeyError):
        return False


def object_positions(demo: h5py.Group) -> dict[str, list[float]] | None:
    """자유롭게 움직이는 물체의 처음 위치. 상태 칸 수가 모델과 맞지 않으면 None (추측하지 않는다)."""
    if "states" not in demo or "model_file" not in demo.attrs:
        return None
    try:
        world = ET.fromstring(demo.attrs["model_file"]).find("worldbody")
    except ET.ParseError:
        return None
    if world is None:
        return None
    joints: list[tuple[str, str]] = []

    def walk(body):  # MuJoCo의 상태는 몸체를 깊이 먼저 따라간 관절 순서다
        for child in body:
            if child.tag == "freejoint":
                joints.append((child.get("name", ""), "free"))
            elif child.tag == "joint":
                joints.append((child.get("name", ""), child.get("type", "hinge")))
            elif child.tag == "body":
                walk(child)

    walk(world)
    if any(t not in JOINT_SIZE for _, t in joints):
        return None
    nq, nv = (sum(JOINT_SIZE[t][i] for _, t in joints) for i in (0, 1))
    state = demo["states"][0]
    if len(state) != 1 + nq + nv:  # 첫 칸은 시각
        return None
    out, q = {}, 1
    for name, kind in joints:
        if kind == "free":
            out[name.removesuffix("_joint0")] = [float(v) for v in state[q:q + 3]]
        q += JOINT_SIZE[kind][0]
    return out


def features(demo: h5py.Group) -> dict:
    eef = demo["obs/ee_pos"][()]
    actions = demo["actions"][()]
    step = np.linalg.norm(np.diff(eef, axis=0), axis=1)
    grip = np.sign(actions[:, -1])
    grip = grip[grip != 0]
    return {"length": int(len(actions)), "path_length": float(step.sum()),
            "idle_ratio": float((step < IDLE_THRESHOLD_M).mean()),
            "gripper_switches": int((np.diff(grip) != 0).sum())}


def diagnose(path: Path) -> dict:
    with h5py.File(path, "r") as f:
        if "data" not in f or not len(f["data"]):
            raise ValueError("data 그룹에 시범이 없습니다")
        names = sorted(f["data"], key=lambda k: int(k.split("_")[1]))
        missing = [k for k in REQUIRED if any(k not in f["data"][n] for n in names)]
        if missing:
            raise ValueError(f"LIBERO 파일에 필요한 항목이 없습니다: {', '.join(missing)}")
        demos, trails, objects = [], [], []
        for n in names:
            d = f["data"][n]
            demos.append({"id": n, **features(d)})
            e = d["obs/ee_pos"][()]
            trails.append(e[np.linspace(0, len(e) - 1, PATH_POINTS).round().astype(int)])
            objects.append(object_positions(d))
        task = ""
        try:
            task = json.loads(f["data"].attrs["problem_info"])["language_instruction"]
        except (KeyError, ValueError, TypeError):
            pass
    summary = {s: {"min": round(float(min(d[s] for d in demos)), 3), "median": round(float(np.median([d[s] for d in demos])), 3),
                   "max": round(float(max(d[s] for d in demos)), 3)} for s in SCORE_SIGNALS}
    constant = [label for s, label in zip(SCORE_SIGNALS, SIGNAL_LABELS) if len({d[s] for d in demos}) == 1]
    P = np.stack(trails)
    pairs = int((np.sqrt(((P[:, None] - P[None]) ** 2).sum(-1)).mean(-1)[np.triu_indices(len(P), 1)] < DUP_THRESHOLD_M).sum())
    spread = None
    if all(o is not None for o in objects):
        shared = set(objects[0]).intersection(*[set(o) for o in objects[1:]]) if len(objects) > 1 else set(objects[0])
        spread = {name: {"x_range_m": round(float(np.ptp([o[name][0] for o in objects])), 3),
                         "y_range_m": round(float(np.ptp([o[name][1] for o in objects])), 3)} for name in sorted(shared)}
    order = []
    if len(demos) > 1:
        scores = quality_scores(demos)
        order = [{"rank": i + 1, "id": d["id"], "score": scores[d["id"]], **{s: d[s] for s in SCORE_SIGNALS}}
                 for i, d in enumerate(sorted(demos, key=lambda d: (scores[d["id"]], d["id"])))]
    return {"format": "libero", "file": path.name, "task": task, "n_demos": len(demos), "signals": summary,
            "constant_signals": constant, "duplicate_pairs": pairs, "duplicate_threshold_m": DUP_THRESHOLD_M,
            "object_start_spread": spread, "reference_order": order, "notice": NOTICE,
            "not_provided": ["추천 개수", "선별", "학습 키트", "성공률 시험", "숙련도 규칙 점검 (라벨 없음)"]}


# 대화의 진단 글에 쓰는 참고 순서 설명. 웹 진단 화면(Format.tsx)과 같은 문장이다 (2026-12-05 사용자 결정)
ORDER_TEXT = ["숙련된 사람의 조작에서 흔한 특징 네 가지를 보고 매긴 점수 순입니다.", "",
              "길이가 짧고, 덜 멈추고, 덜 이동하고, 그리퍼를 덜 여닫을수록 좋다고 평가합니다."]


def message_md(r: dict) -> str:
    """사용자에게 그대로 보여 줄 요약. 숫자는 diagnose의 것만 쓴다."""
    names = dict(zip(SCORE_SIGNALS, SIGNAL_LABELS))
    lines = ["## 진단 결과 (LIBERO)", "", f"파일: {r['file']} · 시범 {r['n_demos']}개" + (f" · 작업: {r['task']}" if r["task"] else ""), "",
             "| 신호 | 최소 | 가운데 | 최대 |", "|---|---|---|---|"]
    lines += [f"| {names[s]} | {v['min']} | {v['median']} | {v['max']} |" for s, v in r["signals"].items()]
    if r["constant_signals"]:
        lines.append(f"\n- 모든 시범의 값이 같아 순서에 영향이 없는 신호: {', '.join(r['constant_signals'])}")
    lines.append(f"\n- 거의 같은 시범(손끝 궤적 평균 거리 {r['duplicate_threshold_m'] * 100:.0f}cm 미만, 이 문턱값은 Can 기준): {r['duplicate_pairs']}쌍")
    if r["object_start_spread"] is None:
        lines.append("- 물체 처음 위치: 읽지 못했습니다")
    else:
        lines.append("- 물체 처음 위치의 폭: " + ", ".join(f"{k} x {v['x_range_m']}m, y {v['y_range_m']}m" for k, v in r["object_start_spread"].items()))
    if r["reference_order"]:
        lines += ["", "### 참고 순서 (앞 10개)", "", *ORDER_TEXT, "",
                  "순서: " + ", ".join(x["id"] for x in r["reference_order"][:10])]
    lines += ["", "만들지 않는 것: " + ", ".join(r["not_provided"])]
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("dataset", type=Path)
    a = p.parse_args()
    print(message_md(diagnose(a.dataset)))


if __name__ == "__main__":
    main()
