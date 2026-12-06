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
from typing import Callable

from mcp.server.fastmcp import FastMCP

from curation_tools import employees as EMP
from curation_tools import server as SRV


def _with_ticket_session(name: str, fn: Callable, pattern) -> Callable:
    if "session_id" not in inspect.signature(fn).parameters:
        return fn

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        sid = kwargs.get("session_id")
        if not sid or not pattern.match(sid):
            raise ValueError(f"{name}: session_id에 티켓 번호를 넣어야 한다 (예: PC-ROB-12)")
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
