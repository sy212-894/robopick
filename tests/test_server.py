"""curation-tools MCP 서버 테스트. 서버를 띄우지 않고 메모리 안에서 MCP 클라이언트로 도구를 호출한다.

실행: python -m pytest tests -q
"""
import json
import os
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from curation_tools import server as srv
from helpers import confirm

DATA = Path(os.environ.get("CURATION_DATA", "C:/curation-data/raw/can_mh_low_dim.hdf5"))
pytestmark = [pytest.mark.skipif(not DATA.exists(), reason="데이터 파일 없음"), pytest.mark.anyio]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    # 실제 runs 폴더와 기록 파일을 건드리지 않도록 임시 폴더로 바꾼다
    monkeypatch.setattr(srv, "RUNS_ROOT", tmp_path / "runs")
    monkeypatch.setattr(srv, "EVENTS_PATH", tmp_path / "events.jsonl")
    monkeypatch.setattr(srv, "DATASETS", {"can_mh": DATA})
    return tmp_path


async def call(session, name, args):
    res = await session.call_tool(name, args)
    return res, (json.loads(res.content[0].text) if res.content else None)


def events(tmp_path):
    return [json.loads(l) for l in (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()]


async def test_tools_listed():
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        names = {t.name for t in (await s.list_tools()).tools}
    assert names == {"check_input", "suggest_datasets", "analyze_data", "recommend_budget", "research_evidence", "pending_analysis", "select_demos", "review_selection", "build_kit", "judge_results",
                     "train_evaluate", "verify_report", "log_event", "ragas_eval", "past_experiments"}


async def test_analyze_then_select(isolated):
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        res, a = await call(s, "analyze_data", {"dataset": "can_mh", "session_id": "conv-1"})
        assert not res.isError and a["dataset"]["n_demos"] == 300 and len(a["conditions"]) == 9
        # 분석에 진단과 추천 개수가 붙는다 (Can: 근거표 추천 135개)
        assert a["recommend"]["budget"] == 135 and a["diagnosis"]["coverage"]["low_cells"]
        # 개수를 주지 않으면 추천 개수로, 분석 ID를 주지 않으면 이 대화의 최근 분석으로 고른다
        await confirm(s, "conv-1", 135)
        res, sel = await call(s, "select_demos", {"session_id": "conv-1"})
        assert not res.isError
    assert sel["checks"]["verdict"] == "pass"
    assert sel["sets"]["curated_135"]["n_demos"] == 135 and sel["budget_basis"].startswith("추천")
    assert sel["evidence"]["status"] == "tested"
    # LLM에 가는 응답에는 시범 ID와 숙련도 라벨이 없어야 한다
    text = json.dumps(a) + json.dumps(sel)
    assert "demo_" not in text and "better" not in text and "worse" not in text
    ev = events(isolated)
    # 분석은 접수 점검(intake)을 먼저 하고 기록한다
    own = [e for e in ev if e["tool"] in ("analyze_data", "select_demos", "check_input")]
    assert [e["event"] for e in own] == ["tool_start", "intake", "tool_end", "tool_start", "tool_end"]
    assert all(e["session_id"] == "conv-1" for e in ev)
    assert own[4]["run_id"] == sel["run_id"]


@pytest.mark.parametrize("args", [
    {"analysis_run_id": "../raw"},                 # 경로 이동 시도
    {"analysis_run_id": "C:/curation-data/raw"},  # 절대 경로
    {"analysis_run_id": "R-does-not-exist"},       # 없는 실행
    {"analysis_run_id": "R-x", "budget": 5000},    # 예산 범위 밖
])
async def test_select_rejects_bad_args(args):
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        res, _ = await s.call_tool("select_demos", args), None
    assert res.isError


async def test_analyze_rejects_unknown_dataset():
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        res = await s.call_tool("analyze_data", {"dataset": "C:/Windows/win.ini"})
    assert res.isError


async def test_log_event(isolated):
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        res, out = await call(s, "log_event", {"stage": "approval", "event": "approved",
                                               "detail": "사람이 학습 계획 승인", "session_id": "conv-1"})
        bad = await s.call_tool("log_event", {"stage": "x", "event": "y", "session_id": "bad id!"})
    assert out == {"ok": True} and bad.isError
    ev = events(isolated)
    assert ev[-1]["stage"] == "approval" and ev[-1]["agent_event"] == "approved"


async def test_review_selection(isolated):
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        # 선별 전에는 검수할 것이 없다
        _, none = await call(s, "review_selection", {"session_id": "conv-r"})
        assert none["verdict"] == "none"
        _, a = await call(s, "analyze_data", {"session_id": "conv-r"})
        await confirm(s, "conv-r", 150, a["run_id"])
        _, sel = await call(s, "select_demos", {"analysis_run_id": a["run_id"], "budget": 150, "session_id": "conv-r"})
        _, rv = await call(s, "review_selection", {"session_id": "conv-r"})
        assert rv["verdict"] == "pass" and rv["run_id"] == sel["run_id"] and rv["issues"] == []
        assert rv["selected"] == {"n_demos": 150, "total_frames": 21833}
        assert rv["training_plan"]["n_sets"] == 5
        assert rv["training_plan"]["num_epochs"] == 400 and rv["training_plan"]["algo"] == "bc_rnn"  # 승인 화면 문구용
        assert "demo_" not in json.dumps(rv) and "better" not in json.dumps(rv)
        # 같은 결과를 두 번 검수하지 않는다
        _, again = await call(s, "review_selection", {"session_id": "conv-r"})
        assert again["verdict"] == "none"
        # 선별 도구 자체 검사의 위치 쏠림 문제는 승인을 막지 않고 경고로 넘어온다 (Square에서 사라지던 경고)
        path = isolated / "runs" / sel["run_id"] / "selection.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["checks"] = {"verdict": "revise", "issues": [{"check": "position_shift", "detail": "칸 안 위치 쏠림: ['x2y1']"}]}
        path.write_text(json.dumps(data), encoding="utf-8")
        _, warn = await call(s, "review_selection", {"run_id": sel["run_id"], "session_id": "conv-r"})
        assert warn["verdict"] == "pass" and [w["check"] for w in warn["warnings"]] == ["position_shift"]
        # 파일을 조작해 예산을 넘기면 revise로 잡는다 (에이전트 보고가 아니라 파일 기준)
        data["selected_ids"] = data["selected_ids"] + data["selected_ids"][:5]
        path.write_text(json.dumps(data), encoding="utf-8")
        _, bad = await call(s, "review_selection", {"run_id": sel["run_id"], "session_id": "conv-r"})
    checks = {i["check"] for i in bad["issues"]}
    assert bad["verdict"] == "revise" and {"budget", "duplicate", "allocation"} <= checks
    assert any(e.get("event") == "review" for e in events(isolated))


async def test_suggest_and_recommend(isolated):
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        _, sg = await call(s, "suggest_datasets", {"goal": "캔을 집어서 통에 옮기기", "session_id": "c-s"})
        assert sg["status"] == "ok" and sg["candidates"][0]["id"] == "can_mh"
        _, none = await call(s, "suggest_datasets", {"goal": "청소 로봇", "session_id": "c-s"})
        assert none["status"] == "no_match" and none["tasks"]
        _, rb = await call(s, "recommend_budget", {"dataset": "can_mh", "budget": 100, "session_id": "c-s"})
        assert rb["recommend"]["budget"] == 135 and rb["lookup"]["status"] == "not_tested"


@pytest.mark.parametrize("name", ["../raw/can_mh_low_dim.hdf5", "C:/x.hdf5", "no_such.hdf5", "a.txt"])
async def test_analyze_rejects_bad_upload_name(name):
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        res = await s.call_tool("analyze_data", {"file_name": name})
    assert res.isError


async def test_pending_analysis(isolated):
    """분석 뒤 선별 전에만 pending. 이번 차례 전에 만든 분석으로는 다시 묻지 않는다."""
    import time
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        _, none = await call(s, "pending_analysis", {"session_id": "p"})
        assert none["status"] == "none"
        t0 = time.time()
        await call(s, "analyze_data", {"session_id": "p"})
        _, p = await call(s, "pending_analysis", {"since_ts": t0, "session_id": "p"})
        assert p["status"] == "pending" and p["default_budget"] == 135 and p["lookup"]["status"] == "tested"
        _, p100 = await call(s, "pending_analysis", {"budget": 100, "since_ts": t0, "session_id": "p"})
        assert p100["default_budget"] == 100 and p100["lookup"]["status"] == "not_tested"
        _, later = await call(s, "pending_analysis", {"since_ts": time.time() + 60, "session_id": "p"})
        assert later["status"] == "none"              # 다음 차례에는 이전 분석으로 묻지 않는다
        await confirm(s, "p", 135)
        await call(s, "select_demos", {"budget": 135, "session_id": "p"})
        _, done = await call(s, "pending_analysis", {"since_ts": t0, "session_id": "p"})
        assert done["status"] == "none"               # 이미 골랐다


def test_suggest_named_data_goes_to_analysis():
    """데이터 이름이나 올린 파일 이름을 말하면 후보를 고르지 않고 분석하라고 돌려준다 (한글 조사가 붙어도)."""
    from curation_tools.suggest import suggest
    assert suggest("lift_mh로 골라줘")["dataset"] == "lift_mh"
    assert suggest("내 파일 my_data.hdf5에서 골라줘")["file_name"] == "my_data.hdf5"
    assert suggest("transport_mh로 골라줘")["status"] == "named"
    assert suggest("캔을 집어 옮기기 학습")["status"] == "ok"
