"""직원 전용 MCP 입구 (8-2). 직원 한 명의 허용 목록에 있는 도구만 올린다.

실행: python -m curation_tools.employee_server --role analyst   (포트는 employees.json)
- 허용하지 않은 도구는 이 입구에 없어 부를 수 없다. log_event도 없다.
- 모든 호출은 PC-티켓번호 형식의 session_id가 있어야 한다. 실행 기록이 티켓에 묶인다.
한계: 직원이 터미널을 쓰면 도구 서버(8800)를 직접 부를 수 있다. 이 입구는 사고를 줄이는 장치이지 격리가 아니다.
"""
from __future__ import annotations

import argparse
import functools
import inspect
import json
import urllib.request
from typing import Callable

from mcp.server.fastmcp import FastMCP

from curation_tools import employees as EMP
from curation_tools import server as SRV


PC_API = "http://127.0.0.1:3100/api"
PC_COMPANY = "a33e9891-7fea-474d-b790-36ace15e6803"


def _issues() -> list[dict]:
    with urllib.request.urlopen(f"{PC_API}/companies/{PC_COMPANY}/issues", timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def request_session(sid: str, issues: Callable[[], list[dict]] = _issues) -> str:
    """하위 티켓(PC-ROB-13)의 대화 ID를 요청 티켓(PC-ROB-10)으로 바꾼다.
    직원 모델이 지시문의 session_id를 무시하고 자기 티켓 번호를 쓰는 일이 실제로 있었다(8-5).
    한 요청의 승인 기록이 하나의 대화 ID에 묶여 있으므로 지시문이 아닌 코드로 맞춘다.
    조회가 안 되면 받은 값을 그대로 쓴다."""
    ident = sid[3:]
    try:
        rows = issues()
        by_id = {r["id"]: r for r in rows}
        cur = next(r for r in rows if r["identifier"] == ident)
        while cur.get("parentId") and cur["parentId"] in by_id:
            cur = by_id[cur["parentId"]]
        return "PC-" + cur["identifier"]
    except Exception:
        return sid


SELECTED_LOCKED = ("check_input", "analyze_data", "recommend_budget", "select_demos")


def selection_done(events: list[dict]) -> bool:
    return any(e.get("tool") == "select_demos" and e.get("event") == "tool_end" and e.get("run_id") for e in events)


def _with_ticket_session(name: str, fn: Callable, pattern) -> Callable:
    if "session_id" not in inspect.signature(fn).parameters:
        return fn

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        sid = kwargs.get("session_id")
        if not sid or not pattern.match(sid):
            raise ValueError(f"{name}: session_id에 티켓 번호를 넣어야 한다 (예: PC-ROB-12)")
        kwargs["session_id"] = request_session(sid)
        if name in SELECTED_LOCKED and selection_done(SRV._events(kwargs["session_id"])):
            raise ValueError(f"{name}: 이 요청은 이미 선별을 마쳤다. 새 분석이나 재선별은 하지 않는다. 키트 단계에서는 build_kit만 쓴다")
        return fn(*args, **kwargs)

    return wrapper


def build(role: str, cfg: dict | None = None) -> FastMCP:
    cfg = cfg or EMP.load()
    names = EMP.tools_of(role, cfg)
    pattern = EMP.session_re(cfg)
    app = FastMCP(f"curation-tools-{role}", host=SRV.HOST, port=cfg["roles"][role]["port"],
                  transport_security=SRV.security)
    for name in names:
        fn = getattr(SRV, name)
        app.tool(name=name)(_with_ticket_session(name, fn, pattern))
    return app


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--role", required=True)
    a = p.parse_args()
    app = build(a.role)
    print(f"[curation-tools:{a.role}] http://{SRV.HOST}:{app.settings.port}/mcp 도구 {EMP.tools_of(a.role)}")
    app.run(transport="streamable-http")
