"""Paperclip 직원별 도구 허용 목록 (8-2). 설정 파일은 employees.json."""
from __future__ import annotations

import json
import re
from pathlib import Path

CONFIG = Path(__file__).with_name("employees.json")


def load(path: Path = CONFIG) -> dict:
    cfg = json.loads(path.read_text(encoding="utf-8"))
    banned = set(cfg["never"])
    ports = [r["port"] for r in cfg["roles"].values()]
    if len(ports) != len(set(ports)):
        raise ValueError("직원 입구 포트가 겹친다")
    for role, spec in cfg["roles"].items():
        bad = banned & set(spec["tools"])
        if bad:
            raise ValueError(f"{role}에게 줄 수 없는 도구: {sorted(bad)}")
    return cfg


def tools_of(role: str, cfg: dict | None = None) -> list[str]:
    cfg = cfg or load()
    if role not in cfg["roles"]:
        raise ValueError(f"알 수 없는 직원: {role!r}. 사용 가능: {sorted(cfg['roles'])}")
    return list(cfg["roles"][role]["tools"])


def session_re(cfg: dict | None = None) -> re.Pattern:
    """직원이 쓰는 대화 ID. Paperclip 티켓 번호 앞에 접두어를 붙인다 (예: PC-ROB-12)."""
    prefix = (cfg or load())["session_prefix"]
    return re.compile(rf"^{re.escape(prefix)}[0-9A-Za-z_-]{{1,70}}$")


def is_employee_session(session_id: str | None, cfg: dict | None = None) -> bool:
    return bool(session_id) and session_id.startswith((cfg or load())["session_prefix"])
