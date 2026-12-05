"""진단만 하는 새 형식(LIBERO, LeRobot)의 데이터 목록과 진단 (specs/05_formats/requirements.md "5-4").

내 컴퓨터의 데이터 폴더(raw)에서 찾는다: `lerobot_*` 폴더와 `libero*/*.hdf5`. 선별, 추천 개수, 학습 키트는 만들지 않는다.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from curation_tools import lerobot, libero

ID_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z_.-]{0,150}$")


def sources(raw: Path) -> dict[str, tuple[str, Path]]:
    """id -> (형식, 경로)."""
    out: dict[str, tuple[str, Path]] = {}
    for d in sorted(raw.glob("lerobot_*")):
        if ID_RE.match(d.name) and lerobot.is_lerobot(d):
            out[d.name] = ("lerobot", d)
    for f in sorted(raw.glob("libero*/*.hdf5")):
        if ID_RE.match(f.stem) and libero.is_libero(f):
            out[f.stem] = ("libero", f)
    return out


def _stamp(kind: str, path: Path) -> float:
    return (path / "meta" / "info.json" if kind == "lerobot" else path).stat().st_mtime


@lru_cache(maxsize=32)
def _diagnose(kind: str, path: Path, stamp: float) -> dict:  # stamp: 파일이 바뀌면 다시 계산한다
    module = lerobot if kind == "lerobot" else libero
    report = module.diagnose(path)
    return {**report, "message_md": module.message_md(report)}


def detail(raw: Path, source_id: str) -> dict | None:
    """진단 하나. 목록에 없으면 None, 읽을 수 없으면 ValueError."""
    found = sources(raw).get(source_id)
    if found is None:
        return None
    kind, path = found
    try:
        return {"id": source_id, **_diagnose(kind, path, _stamp(kind, path))}
    except (OSError, KeyError, RuntimeError, TypeError) as e:
        raise ValueError(f"읽을 수 없는 데이터입니다: {e}") from e


def listing(raw: Path) -> list[dict]:
    """목록 화면에 보일 요약. 읽지 못한 데이터는 이유를 적어 남긴다."""
    out = []
    for source_id, (kind, _) in sources(raw).items():
        try:
            r = detail(raw, source_id)
            out.append({"id": source_id, "format": kind, "task": r["task"], "n_demos": r["n_demos"], "error": None})
        except ValueError as e:
            out.append({"id": source_id, "format": kind, "task": "", "n_demos": None, "error": str(e)})
    return out
