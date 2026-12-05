"""check_input: 데이터를 분석하기 전에 지원 범위인지 점검한다 (C2, 14주차 입력 레일).

판정과 안내 문장은 모두 이 코드가 만든다 (LLM이 옮겨 쓰지 않는다). 지원 범위의 값은 support.json에 두고,
웹 첫 화면(/api/support)도 같은 파일을 읽는다.

막는 것: U1 다른 로봇, U2 이미지만 있는 파일, U3 필수 항목 빠짐, U4 다른 행동 구성, U5 robomimic 구조가 아님,
TASK 지원하지 않는 작업, FEW 시범이 너무 적음, LIBERO 진단만 하는 형식(선별은 막고 진단을 보여 준다).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import h5py

SUPPORT_PATH = Path(__file__).resolve().parent / "support.json"
HDF5_MAGIC = b"\x89HDF\r\n\x1a\n"
DEMO_RE = re.compile(r"^demo_\d+$")
MIN_COLS = {"object": 7, "robot0_eef_pos": 3}  # 분석이 읽는 열 수 (물체 위치 3 + 회전 4, 팔 끝 위치 3)


def support() -> dict:
    return json.loads(SUPPORT_PATH.read_text(encoding="utf-8"))


def problem(code: str, reason: str, alternative: str) -> dict:
    return {"code": code, "reason": reason, "alternative": alternative}


def not_robomimic(reason: str) -> dict:
    return problem("U5", reason, f"지원하는 형식으로 준비해 주세요: {support()['format']}")


def _env(data: h5py.Group, rules: dict, problems: list, warnings: list, info: dict) -> None:
    """환경 정보(env_args)에서 로봇과 작업을 확인한다."""
    fix = "robomimic이 만든 원본처럼 data 그룹의 env_args에 env_name과 env_kwargs.robots를 넣어 주세요"
    if "env_args" not in data.attrs:
        problems.append(problem("U3", "data 그룹에 env_args(환경 정보)가 없습니다", fix))
        return
    try:
        env = json.loads(data.attrs["env_args"])
        name, robots = env.get("env_name"), (env.get("env_kwargs") or {}).get("robots")
    except (ValueError, TypeError, AttributeError):
        problems.append(problem("U3", "env_args를 읽을 수 없습니다 (JSON 형식이 아님)", fix))
        return
    robots = [robots] if isinstance(robots, str) else list(robots or [])
    info.update(env_name=name, robots=robots)
    if not name:
        problems.append(problem("U3", "env_args에 env_name(작업 이름)이 없습니다", fix))
    if not robots:
        problems.append(problem("U3", "env_args에 robots(로봇 종류)가 없어 로봇을 확인할 수 없습니다", fix))
    elif any(r != rules["robot"] for r in robots):
        problems.append(problem("U1", f"로봇이 {', '.join(map(str, robots))}입니다. {rules['robot']}만 지원합니다",
                                f"{rules['robot']} 로봇 데이터를 사용해 주세요"))
    if name in rules["unsupported_envs"]:
        problems.append(problem("TASK", f"{rules['unsupported_envs'][name]} 작업은 지원하지 않습니다",
                                f"지원하는 작업: {', '.join(rules['known_envs'].values())}"))
    elif name and name not in rules["known_envs"]:
        warnings.append(f"작업 {name}은 확인한 목록에 없습니다. 근거 없음이며 학습 키트의 시험이 안 될 수 있습니다")


def _demos(data: h5py.Group, names: list[str], rules: dict, problems: list, info: dict) -> None:
    """모든 시범의 항목과 열 수를 확인한다 (값은 읽지 않고 모양만 본다)."""
    missing: dict[str, int] = {}
    narrow: set[str] = set()
    dims: set[int] = set()
    images_only = 0
    for n in names:
        d = data[n]
        obs = d["obs"] if "obs" in d else {}
        if "object" not in obs and "robot0_eef_pos" not in obs and any("image" in k for k in obs):
            images_only += 1
        else:
            for k in rules["required_obs"]:
                if k not in obs:
                    missing[f"obs/{k}"] = missing.get(f"obs/{k}", 0) + 1
                elif k in MIN_COLS and (obs[k].ndim != 2 or obs[k].shape[1] < MIN_COLS[k]):
                    narrow.add(f"obs/{k} (열 {MIN_COLS[k]}개 이상 필요)")
        if "actions" not in d:
            missing["actions"] = missing.get("actions", 0) + 1
        else:
            a = d["actions"]
            dims.add(a.shape[1] if a.ndim == 2 else 0)
        if "num_samples" not in d.attrs:
            missing["num_samples"] = missing.get("num_samples", 0) + 1
    if images_only:
        problems.append(problem("U2", f"시범 {images_only}개에 이미지만 있고 상태 값(물체·팔 끝 좌표)이 없습니다",
                                "robomimic의 dataset_states_to_obs로 low_dim(좌표 값) 형식을 다시 뽑아 주세요"))
    if missing:
        items = ", ".join(f"{k} (시범 {v}개)" for k, v in missing.items())
        problems.append(problem("U3", f"필수 항목이 빠졌습니다: {items}", "빠진 항목을 넣어 데이터를 다시 만들어 주세요"))
    if narrow:
        problems.append(problem("U3", f"값의 열 수가 모자랍니다: {', '.join(sorted(narrow))}", "robomimic low_dim 형식의 값을 넣어 주세요"))
    wrong = sorted(x for x in dims if x != rules["action_dim"])
    if wrong:
        problems.append(problem("U4", f"행동이 {', '.join(map(str, wrong))}차원입니다. 한 팔의 {rules['action_dim']}차원만 지원합니다",
                                "이 데이터는 선별할 수 없습니다. 선별 규칙 점검만 하는 기능은 아직 없습니다"))
    info["action_dim"] = sorted(dims)[0] if len(dims) == 1 else None


def _libero_report(path: Path) -> dict | None:
    """LIBERO 파일이면 선별은 막고 진단을 안내에 담는다. 아니거나 진단을 못 하면 None (보통의 점검으로)."""
    from curation_tools import libero

    if not libero.is_libero(path):
        return None
    try:
        d = libero.diagnose(path)
    except (OSError, KeyError, RuntimeError, TypeError, ValueError, AttributeError):
        return None
    p = problem("LIBERO", "LIBERO 형식입니다. 진단만 하고 선별, 추천 개수, 학습 키트는 만들지 않습니다",
                "선별과 학습 키트가 필요하면 robomimic 형식의 Panda 데이터를 사용해 주세요")
    text = "\n".join(["## 이 데이터는 진단만 합니다", "", p["reason"] + ".", "", libero.message_md(d)])
    return {"supported": False, "problems": [p], "warnings": [], "message_md": text,
            "info": {"file": path.name, "format": "libero", "n_demos": d["n_demos"]}}


def check(path: Path) -> dict:
    """파일 하나를 점검한다. 반환: supported, problems(이유와 대안), warnings, info, message_md(사용자에게 보여줄 안내)."""
    path = Path(path)
    diagnosis_only = _libero_report(path)
    if diagnosis_only:
        return diagnosis_only
    rules = support()["rules"]
    problems: list[dict] = []
    warnings: list[str] = []
    info: dict = {"file": path.name}
    try:
        with open(path, "rb") as f:
            head = f.read(len(HDF5_MAGIC))
        if head != HDF5_MAGIC:
            problems.append(not_robomimic("HDF5 파일이 아닙니다"))
        else:
            with h5py.File(path, "r") as f:
                data = f.get("data")
                if not isinstance(data, h5py.Group) or not len(data):
                    problems.append(not_robomimic("robomimic 구조가 아닙니다 (data 그룹에 시범이 없음)"))
                elif not all(DEMO_RE.match(k) and isinstance(data[k], h5py.Group) for k in data):
                    problems.append(not_robomimic("robomimic 구조가 아닙니다 (data 아래가 demo_0, demo_1, ... 이 아님)"))
                else:
                    names = list(data)
                    info["n_demos"] = len(names)
                    train = f.get("mask/train")
                    candidates = len(train) if train is not None else len(names)
                    info["n_candidates"] = candidates
                    _env(data, rules, problems, warnings, info)
                    _demos(data, names, rules, problems, info)
                    if candidates < rules["min_demos"]:
                        problems.append(problem("FEW", f"선별 후보가 {candidates}개입니다. {rules['min_demos']}개 이상이어야 합니다",
                                                "시범을 더 모아 주세요"))
    except (OSError, KeyError, RuntimeError, TypeError, ValueError, AttributeError):  # 항목의 종류나 모양이 예상과 다른 파일
        problems.append(not_robomimic("파일을 읽을 수 없습니다 (손상되었거나 robomimic 구조가 아님)"))
    return {"supported": not problems, "problems": problems, "warnings": warnings, "info": info,
            "message_md": message(path.name, problems, warnings)}


def message(name: str, problems: list[dict], warnings: list[str]) -> str:
    if not problems:
        return "\n".join([f"접수 점검 통과: {name}"] + [f"- 주의: {w}" for w in warnings])
    lines = ["## 이 데이터는 선별할 수 없습니다", "", f"파일: {name}", ""]
    for p in problems:
        lines += [f"- **이유**: {p['reason']}", f"  - **대안**: {p['alternative']}"]
    lines += ["", f"지원하는 형식: {support()['format']}, {support()['rules']['robot']} 로봇. 분석, 선별, 학습 키트는 만들지 않았습니다."]
    return "\n".join(lines)
