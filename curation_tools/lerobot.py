"""LeRobot(v3, parquet) 읽기: 진단과 '검증 안 된 참고 순서' (specs/05_formats/plan.md "5-3").

추천 개수, 선별, 학습 키트는 만들지 않는다. 손끝 위치, 물체 위치, 숙련도 라벨, 시험 환경이 없어 순서가 맞는지 확인할 수 없다.
신호의 계산 방법과 문턱값은 구현 전에 plan.md에 적은 것이다. 영상은 읽지 않는다.

사용: python -m curation_tools.lerobot <데이터셋 폴더>   (pyarrow 필요)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

NOTICE = "검증 안 된 참고 순서입니다. 근거 없음: 이 데이터에서 순서가 맞는지 확인할 라벨이 없고, 학습 실험도 없습니다"
IDLE_THRESHOLD = 0.5  # 프레임 간 관절 변화 크기 (파일의 단위 그대로)
GRIP_MARGIN = 0.1  # 그리퍼 값 5%~95% 폭의 이 비율만큼 가운데를 벗어나야 열림/닫힘이 바뀐다
GRIPPERS = ("gripper.pos", "main_gripper")  # 이름 목록의 마지막 칸 (plan.md "5-3 표본 늘리기")
MISSING = ["손끝 위치 (관절 값만 있음)", "물체 위치 (영상은 읽지 않음)", "숙련도 라벨", "시험 환경 (시뮬레이터)", "거의 같은 시범 세기 (관절 기준 문턱값의 근거 없음)"]
NOT_PROVIDED = ["추천 개수", "선별", "학습 키트", "성공률 시험", "숙련도 규칙 점검 (라벨 없음)"]


def is_lerobot(path: Path) -> bool:
    return path.is_dir() and (path / "meta" / "info.json").is_file()


def read_info(root: Path) -> dict:
    try:
        info = json.loads((root / "meta" / "info.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"meta/info.json을 읽지 못했습니다: {e}") from e
    if not str(info.get("codebase_version", "")).startswith("v3"):
        raise ValueError(f"LeRobot v3 데이터만 읽습니다 (파일의 버전: {info.get('codebase_version')})")
    names = (info.get("features", {}).get("observation.state") or {}).get("names")
    if not isinstance(names, list) or len(names) < 2 or names[-1] not in GRIPPERS:
        raise ValueError(f"관절 이름 목록의 마지막이 {' 또는 '.join(GRIPPERS)}인 데이터만 읽습니다 (파일: {names})")
    return info


def read(root: Path) -> dict:
    """폴더에서 에피소드별 관절 값(프레임 순)을 읽는다. meta의 개수와 다르면 거절한다."""
    info = read_info(root)
    try:
        import pyarrow.parquet as pq
    except ImportError as e:
        raise ValueError("LeRobot 데이터를 읽으려면 pyarrow가 필요합니다 (이 환경에 설치되어 있지 않음)") from e
    files = sorted((root / "data").rglob("*.parquet"))
    if not files:
        raise ValueError("data 폴더에 parquet 파일이 없습니다")
    columns = ["observation.state", "episode_index", "frame_index"]
    try:
        tables = [pq.read_table(f, columns=columns) for f in files]
        state = np.array([row for t in tables for row in t["observation.state"].to_pylist()], dtype=float)
        episode, frame = (np.concatenate([t[c].to_numpy() for t in tables]) for c in columns[1:])
    except Exception as e:  # 열이 없거나 파일이 깨진 경우
        raise ValueError(f"parquet 파일을 읽지 못했습니다: {e}") from e
    width = len(info["features"]["observation.state"]["names"])
    if state.ndim != 2 or state.shape[1] != width or not np.isfinite(state).all():
        raise ValueError("관절 값의 칸 수가 설명과 다르거나 숫자가 아닌 값이 있습니다")
    order = np.lexsort((frame, episode))
    state, episode = state[order], episode[order]
    ids, starts = np.unique(episode, return_index=True)
    if len(ids) != info.get("total_episodes") or len(state) != info.get("total_frames"):
        raise ValueError(f"에피소드·프레임 수가 meta/info.json과 다릅니다 (읽음 {len(ids)}·{len(state)}, 설명 {info.get('total_episodes')}·{info.get('total_frames')}). 일부만 받은 데이터일 수 있습니다")
    task = ""
    try:
        rows = pq.read_table(root / "meta" / "tasks.parquet").to_pylist()
        task = " / ".join(str(r.get("task") or r.get("__index_level_0__")) for r in rows)
    except Exception:  # 작업 설명은 없어도 진단할 수 있다
        pass
    return {"name": root.name, "robot": str(info.get("robot_type", "")), "task": task,
            "episodes": {int(i): s for i, s in zip(ids, np.split(state, starts[1:]))}}


def gripper_range(episodes: dict[int, np.ndarray]) -> tuple[float, float]:
    values = np.concatenate([s[:, -1] for s in episodes.values()])
    return float(np.percentile(values, 5)), float(np.percentile(values, 95))


def features(state: np.ndarray, lo: float, hi: float) -> dict:
    if len(state) < 2:
        raise ValueError("프레임이 2개보다 적은 에피소드가 있습니다")
    step = np.linalg.norm(np.diff(state[:, :-1], axis=0), axis=1)
    switches = 0
    if hi > lo:
        mid, margin = (lo + hi) / 2, GRIP_MARGIN * (hi - lo)
        g = state[:, -1]
        side = np.where(g > mid + margin, 1, np.where(g < mid - margin, -1, 0))
        side = side[side != 0]  # 사이 값은 직전 상태 유지
        switches = int((np.diff(side) != 0).sum())
    return {"length": int(len(state)), "path_length": float(step.sum()),
            "idle_ratio": float((step < IDLE_THRESHOLD).mean()), "gripper_switches": switches}


def is_motionless(state: np.ndarray) -> bool:
    """그리퍼를 뺀 관절이 한 프레임도 정지 기준 이상 움직이지 않은 에피소드 (프레임 1개 포함)."""
    return len(state) < 2 or bool((np.linalg.norm(np.diff(state[:, :-1], axis=0), axis=1) < IDLE_THRESHOLD).all())


def diagnose_data(data: dict) -> dict:
    from curation_tools.select_demos import SCORE_SIGNALS, SIGNAL_LABELS, quality_scores

    episodes = data["episodes"]
    lo, hi = gripper_range(episodes)
    still = [i for i in sorted(episodes) if is_motionless(episodes[i])]  # 짧고 덜 움직여서 앞 순서가 되어 버린다
    demos = [{"id": f"episode_{i}", **features(episodes[i], lo, hi)} for i in sorted(episodes) if i not in still]
    if not demos:
        raise ValueError("움직임이 있는 에피소드가 없습니다")
    summary = {s: {"min": round(float(min(d[s] for d in demos)), 3), "median": round(float(np.median([d[s] for d in demos])), 3),
                   "max": round(float(max(d[s] for d in demos)), 3)} for s in SCORE_SIGNALS}
    constant = [label for s, label in zip(SCORE_SIGNALS, SIGNAL_LABELS) if len({d[s] for d in demos}) == 1]
    order = []
    if len(demos) > 1:
        scores = quality_scores(demos)
        order = [{"rank": i + 1, "id": d["id"], "score": scores[d["id"]], **{s: d[s] for s in SCORE_SIGNALS}}
                 for i, d in enumerate(sorted(demos, key=lambda d: (scores[d["id"]], d["id"])))]
    return {"format": "lerobot", "file": data["name"], "robot": data["robot"], "task": data["task"], "n_demos": len(episodes),
            "excluded_motionless": [f"episode_{i}" for i in still],
            "signals": summary, "constant_signals": constant, "idle_threshold": IDLE_THRESHOLD,
            "gripper_range_5_95": [round(lo, 3), round(hi, 3)], "reference_order": order, "notice": NOTICE,
            "missing": MISSING, "not_provided": NOT_PROVIDED}


def diagnose(root: Path) -> dict:
    return diagnose_data(read(root))


def message_md(r: dict) -> str:
    """사용자에게 그대로 보여 줄 요약. 숫자는 diagnose의 것만 쓴다."""
    from curation_tools.select_demos import SCORE_SIGNALS, SIGNAL_LABELS

    names = dict(zip(SCORE_SIGNALS, SIGNAL_LABELS))
    lines = ["## 진단 결과 (LeRobot, 관절 기준, 근거 없음)", "",
             f"데이터: {r['file']} · 로봇: {r['robot'] or '적혀 있지 않음'} · 에피소드 {r['n_demos']}개" + (f" · 작업: {r['task']}" if r["task"] else ""), "",
             "| 신호 | 최소 | 가운데 | 최대 |", "|---|---|---|---|"]
    lines += [f"| {names[s]} | {v['min']} | {v['median']} | {v['max']} |" for s, v in r["signals"].items()]
    lines.append(f"\n- 이동 거리와 정지 비율은 관절 값의 변화로 계산했습니다 (정지: 프레임 간 변화 {r['idle_threshold']} 미만, 파일의 단위 그대로). 다른 형식의 값과 비교할 수 없습니다")
    if r["excluded_motionless"]:
        lines.append(f"- 팔이 한 번도 정지 기준을 넘게 움직이지 않아 위 표와 참고 순서에서 뺀 에피소드 {len(r['excluded_motionless'])}개: {', '.join(r['excluded_motionless'])}")
    if r["constant_signals"]:
        lines.append(f"- 모든 에피소드의 값이 같아 순서에 영향이 없는 신호: {', '.join(r['constant_signals'])}")
    lines.append("- 쓰지 못한 것: " + ", ".join(r["missing"]))
    if r["reference_order"]:
        lines += ["", "### 참고 순서 (앞 10개)", "", r["notice"] + ".", "",
                  "순서: " + ", ".join(x["id"] for x in r["reference_order"][:10])]
    lines += ["", "만들지 않는 것: " + ", ".join(r["not_provided"])]
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("dataset", type=Path)
    a = p.parse_args()
    try:
        print(message_md(diagnose(a.dataset)))
    except ValueError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
