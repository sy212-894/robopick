"""선별안(C3)과 확정(C5): 표에는 근거와 예상 시간이 빠짐없이 있고, 확정 없이는 선별·키트를 만들 수 없다.

실행: python -m pytest tests/test_plans.py -q
"""
import dataclasses
import json
import time
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session
from starlette.testclient import TestClient

from analysis import unsupported_inputs as U
from curation_tools import check_report as C
from curation_tools import judge as J
from curation_tools import plans as P
from curation_tools import server as srv
from curation_tools import train_eval as T
from helpers import confirm
from webapi import app as web

pytestmark = pytest.mark.skipif(not U.SOURCE.exists(), reason="Lift 데이터 파일 없음")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    (tmp_path / "up").mkdir()
    monkeypatch.setattr(srv, "RUNS_ROOT", tmp_path / "runs")
    monkeypatch.setattr(srv, "EVENTS_PATH", tmp_path / "events.jsonl")
    monkeypatch.setattr(srv, "UPLOAD_ROOT", tmp_path / "up")
    monkeypatch.setattr(T, "RESULTS_STORE", tmp_path / "store")
    return tmp_path


async def call(s, name, args):
    res = await s.call_tool(name, args)
    assert not res.isError, res.content
    return json.loads(res.content[0].text)


def events(tmp_path):
    return [json.loads(x) for x in (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def budgets(options):
    return [o["budget"] for o in options]


def test_options_with_evidence():
    o = P.options("can_mh", 270)
    assert budgets(o) == [60, 135, 270]
    assert o[1]["recommended"] and "추천" in o[1]["label"] and "전체" in o[2]["label"]
    assert "실험함" in o[0]["evidence"] and "실험함" in o[1]["evidence"] and "%" in o[1]["evidence"]
    assert "선별 안 함" in o[2]["evidence"]
    assert [x["minutes"] for x in o] == [38, 25, 25]


def test_options_lift_after_main_run():
    o = P.options("lift_mh", 270)
    assert o[1]["recommended"] and "160 epoch" in o[1]["evidence"] and "더 길게 학습했을 때" in o[1]["evidence"]


def test_options_without_evidence():
    o = P.options("my_data", 270)
    assert budgets(o) == [60, 150, 270] and "기본값" in o[1]["label"] and not any(x["recommended"] for x in o)
    assert all("근거 없음" in x["evidence"] for x in o) and all(isinstance(x["minutes"], int) for x in o)


@pytest.mark.parametrize("n,expected", [(40, [40]), (60, [60]), (100, [60, 100]), (150, [60, 150]), (151, [60, 150, 151])])
def test_options_stay_within_candidates(n, expected):
    assert budgets(P.options("my_data", n)) == expected


@pytest.mark.parametrize("requested,default,note", [(0, 135, False), (100, 100, False), (500, 135, True), (3, 135, True)])
def test_default_budget_stays_selectable(requested, default, note):
    got, why = P.default_budget("can_mh", 270, requested)
    assert got == default and bool(why) is note


def test_default_budget_for_small_file():
    assert P.default_budget("my_data", 20, 0)[0] == 20


def test_method_table():
    can, square = P.methods("can_mh"), P.methods("square_mh")
    assert [m["epochs"] for m in can] == [400, 400, 200] and [m["epochs"] for m in square] == [600, 600, 400]
    assert [m["minutes"] for m in can] == [25, 13, 10] and [m["minutes"] for m in square] == [38, 20, 16]
    assert P.methods("my_data") == can
    md = P.methods_md("can_mh", 135)
    assert "135개 기준" in md and "약 75분" in md and "예상" in md and "train_quick.ipynb" in md
    table = P.options_md(P.options("can_mh", 270))
    assert "측정 안 됨" not in table + md and "실측" not in table + md and "약 38분" in table


@pytest.mark.anyio
async def test_selection_needs_matching_confirmation(isolated):
    U.base_copy(U.SOURCE, isolated / "up" / "mine.hdf5", 80)
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        t0 = time.time()
        a = await call(s, "analyze_data", {"file_name": "mine.hdf5", "session_id": "c"})
        p = await call(s, "pending_analysis", {"since_ts": t0, "session_id": "c"})
        n = p["n_candidates"]
        assert p["status"] == "pending" and budgets(p["plans"])[-1] == n and p["default_budget"] <= n
        assert "근거 없음" in p["plans_md"] and "몇 개를 고를지" in p["plans_md"] and "어떻게 학습할지" in p["methods_md"]
        assert "150개를 쓰며" not in p["recommend"]["reason"] + a["recommend"]["reason"] and f"{n}개이며" in p["recommend"]["reason"]

        async def refused(budget, sid="c"):
            res = await s.call_tool("select_demos", {"budget": budget, "session_id": sid, "analysis_run_id": a["run_id"]})
            assert res.isError, "확정 없이 선별됨"
            return res.content[0].text

        assert "확정" in await refused(20)                                   # 확정 전
        assert "확정" in (await s.call_tool("select_demos", {"budget": 20, "analysis_run_id": a["run_id"]})).content[0].text  # 대화 ID 없음
        await confirm(s, "c", 20, a["run_id"])
        assert "20" in await refused(30)                                     # 확정한 개수와 다름
        await refused(20, sid="other")                                       # 다른 대화의 확정은 쓸 수 없음
        await confirm(s, "c", 20, a["run_id"], event="rejected")
        await refused(20)                                                    # 확정 뒤 취소
        assert not list((isolated / "runs").glob("*select*"))
        kit = await call(s, "build_kit", {"session_id": "c"})
        assert kit["status"] == "no_target"
        await confirm(s, "c", 20, a["run_id"])
        sel = await call(s, "select_demos", {"budget": 20, "session_id": "c"})
        # 검수 전에는 키트를 만들 수 없고, 실행 ID를 직접 줘도 마찬가지
        assert (await call(s, "build_kit", {"session_id": "c", "run_id": sel["run_id"]}))["status"] == "no_target"
        await call(s, "review_selection", {"session_id": "c"})
        assert (await call(s, "build_kit", {"session_id": "other", "run_id": sel["run_id"]}))["status"] == "no_target"
        built = await call(s, "build_kit", {"session_id": "c"})
        assert built["status"] == "ok"
        # 키트 안내에 코드가 붙이는 예상 시간(묶음당 38분, 비교 3묶음 114분)은 숫자 대조에서 원본이 있는 값이다
        assert C.check("예상 약 38분, 약 114분", [sel["run_id"]], isolated / "runs")["unmatched"] == []
    ev = events(isolated)
    shown = [e for e in ev if e["event"] == "plans_shown"]
    assert shown and shown[0]["budgets"] == budgets(p["plans"]) and shown[0]["default"] == p["default_budget"]
    assert len([e for e in ev if e["event"] == "gate_refused"]) == 5


@pytest.mark.anyio
async def test_selecting_all_candidates(isolated):
    U.base_copy(U.SOURCE, isolated / "up" / "mine.hdf5", 40)
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        a = await call(s, "analyze_data", {"file_name": "mine.hdf5", "session_id": "all"})
        n = a["dataset"]["n_candidates"]
        await confirm(s, "all", n, a["run_id"])
        sel = await call(s, "select_demos", {"budget": n, "session_id": "all"})
        assert sel["all_selected"] and sel["budget_basis"].startswith("전체") and sel["evidence"]["status"] == "all"
        assert sel["checks"]["verdict"] == "pass"
        assert (await call(s, "review_selection", {"session_id": "all"}))["verdict"] == "pass"
        kit = await call(s, "build_kit", {"session_id": "all"})
    assert kit["status"] == "ok" and [f for f in kit["kit_files"] if f.endswith(".ipynb")] == [
        "train_curated.ipynb", "train_quick.ipynb", "train_confirm.ipynb"]
    assert kit["kit_files"]["train_curated.ipynb"]["title"] == "전체 데이터로 학습"
    plan = json.loads((isolated / "runs" / sel["run_id"] / "plan" / "plan.json").read_text(encoding="utf-8"))
    doc = {"fingerprint": plan["fingerprint"], "run_id": plan["run_id"], "mode": "main", "eval_seed": 12345, "policy_seed": "EVAL_SEED+i",
           "runs": {"a": {"set": f"curated_{n}", "seed": 1, "by_epoch": {str(plan["config"]["num_epochs"]): {"outcomes": [1, 0, 1]}}}}}
    judged = J.judge(doc, isolated / "runs")
    assert judged["kind"] == "check" and judged["all_selected"] and list(judged["rates"]) == ["train"] and "선별 안 함" in judged["note"]
    out = isolated / "runs" / kit["run_id"] / "kit"
    assert not (out / "train_compare.ipynb").exists() and "train_compare" not in (out / "README.txt").read_text(encoding="utf-8")


@pytest.mark.anyio
async def test_uploaded_file_cannot_borrow_evidence_by_name(isolated):
    U.base_copy(U.SOURCE, isolated / "up" / "can_mh.hdf5", 40)
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        a = await call(s, "analyze_data", {"file_name": "can_mh.hdf5", "session_id": "n"})
    assert a["dataset"]["name"] == "my_can_mh" and a["recommend"]["budget"] is None


def test_kit_data_with_dash_in_name_downloads(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "settings", dataclasses.replace(web.settings, runs_root=tmp_path))
    (tmp_path / "R-x").mkdir()
    (tmp_path / "R-x" / "my-data.v2_curated.hdf5").write_bytes(b"h5")
    c = TestClient(web.app)
    assert c.get("/api/kit/R-x/my-data.v2_curated.hdf5").content == b"h5"
    assert c.get("/api/kit/R-x/..%5C..%5Cx_curated.hdf5").status_code in (400, 404)
    assert c.get("/api/kit/R-x/.._curated.hdf5").status_code == 400
