"""가중치(C4): 기본값은 지금까지와 같은 시범을 고르고, 바꾸면 결과가 달라지며 '근거 없음'이 따라다닌다.

실행: python -m pytest tests/test_weights.py -q
"""
import dataclasses
import json
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session
from starlette.testclient import TestClient

from curation_tools import judge as J
from curation_tools import select_demos as S
from curation_tools import server as srv
from curation_tools import train_eval as T
from helpers import confirm
from webapi import app as web

RUNS = Path("C:/curation-data/runs")
CAN = RUNS / "R-20261011-analyze01" / "analysis.json"
SAVED = [("R-20261012-select-b135", 135), ("R-20261011-select-main", 150), ("R-20261012-square-select", 150)]
# validation.md에 계산 전에 적은 세 경우 (길이, 정지 비율, 이동 거리, 그리퍼 개폐)
CHANGED = ["3,1,1,1", "0,1,1,1", "1,1,1,3"]
pytestmark = pytest.mark.skipif(not CAN.exists(), reason="Can 분석 결과 없음")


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


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


@pytest.mark.parametrize("text,expected", [("", (1, 1, 1, 1)), ("1,1,1,1", (1, 1, 1, 1)), ("2,2,2,2", (1, 1, 1, 1)),
                                           ("3 1 1 1", (3, 1, 1, 1)), (" 2, 0, 0, 0 ", (1, 0, 0, 0)), ("2,2,0,2", (1, 1, 0, 1))])
def test_parse_weights(text, expected):
    assert S.parse_weights(text) == expected


@pytest.mark.parametrize("text", ["0,0,0,0", "4,1,1,1", "1,1,1", "1,1,1,1,1", "a,1,1,1", "-1,1,1,1", "1.5,1,1,1"])
def test_bad_weights_are_refused(text):
    with pytest.raises(ValueError, match="가중치"):
        S.parse_weights(text)


@pytest.mark.parametrize("run,budget", SAVED)
@pytest.mark.parametrize("weights", [None, (2, 2, 2, 2)])
def test_default_weights_pick_the_same_demos_as_before(run, budget, weights):
    if not (RUNS / run / "selection.json").exists():
        pytest.skip("저장된 선별 결과 없음")
    saved = load(RUNS / run / "selection.json")
    analysis = load(RUNS / saved["analysis_run_id"] / "analysis.json")
    got = S.select(analysis, budget, weights=weights)
    assert got["selected_ids"] == saved["selected_ids"]
    assert got["custom_weights"] is False and got["changed_from_default"] == 0


@pytest.mark.parametrize("text", CHANGED)
def test_changed_weights_change_the_selection_and_preview_counts_it(text):
    analysis = load(CAN)
    base = S.select(analysis, 135)
    got = S.select(analysis, 135, weights=S.parse_weights(text))
    diff = len(set(got["selected_ids"]) - set(base["selected_ids"]))
    assert diff > 0 and got["custom_weights"] and got["changed_from_default"] == diff
    assert S.preview(analysis, 135, S.parse_weights(text)) == {"budget": 135, "custom": True, "changed": diff,
                                                              "weights": list(S.parse_weights(text))}
    # 칸별 개수(배분)와 무작위 기준선은 가중치와 상관없이 같다
    assert [a["planned"] for a in got["allocation"]] == [a["planned"] for a in base["allocation"]]
    assert got["sets"]["random_135"] == base["sets"]["random_135"]


def fake_results(plan):
    ep = str(plan["config"]["num_epochs"])
    runs = {f"{name}|seed1": {"set": name, "seed": 1, "by_epoch": {ep: {"outcomes": [1, 0] * 50}}} for name in ("curated_135", "random_135", "train")}
    return {"fingerprint": plan["fingerprint"], "run_id": plan["run_id"], "mode": "main", "eval_seed": 12345,
            "policy_seed": "EVAL_SEED+i", "runs": runs}


@pytest.mark.anyio
async def test_changed_weights_need_their_own_confirmation_and_never_borrow_evidence(isolated):
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        a = await call(s, "analyze_data", {"session_id": "w"})

        async def refused(weights):
            res = await s.call_tool("select_demos", {"budget": 135, "weights": weights, "session_id": "w"})
            assert res.isError, weights
            assert "가중치" in res.content[0].text

        await confirm(s, "w", 135, a["run_id"])                       # 가중치 표시가 없는 확정은 기본 가중치의 확정
        await refused("3,1,1,1")
        await confirm(s, "w", 135, a["run_id"], weights="3,1,1,1")
        await refused("")                                             # 기본 가중치
        await refused("1,3,1,1")
        await refused("0,0,0,0")
        sel = await call(s, "select_demos", {"budget": 135, "weights": "3 1 1 1", "session_id": "w"})
        assert sel["custom_weights"] and sel["changed_from_default"] > 0
        assert "근거 없음" in sel["budget_basis"] and sel["evidence"] == {"status": "custom_weights", "budget": 135, "rows": []}
        assert (await call(s, "review_selection", {"session_id": "w"}))["verdict"] == "pass"
        kit = await call(s, "build_kit", {"session_id": "w"})
    run = isolated / "runs" / kit["run_id"]
    readme = (run / "kit" / "README.txt").read_text(encoding="utf-8")
    assert "근거 없음" in readme and "길이 3" in readme and "비슷한 실험 결과" not in readme and "근거(" not in readme
    assert all("근거표" not in f.get("after", "") and "비슷한 실험" not in f.get("after", "") for f in kit["kit_files"].values())
    plan = load(run / "plan" / "plan.json")
    assert plan["weights"] == [3, 1, 1, 1]
    judged = J.judge(fake_results(plan), isolated / "runs")
    assert judged["evidence"] == {"status": "custom_weights", "same_plan": False, "rows": [], "reproduce": []}
    assert "근거 없음" in judged["note"]


@pytest.mark.anyio
async def test_proportional_weights_count_as_default(isolated):
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        a = await call(s, "analyze_data", {"session_id": "p"})
        await confirm(s, "p", 135, a["run_id"], weights="2,2,2,2")
        sel = await call(s, "select_demos", {"budget": 135, "session_id": "p"})
    assert not sel["custom_weights"] and sel["evidence"]["status"] == "tested" and "근거 없음" not in sel["budget_basis"]


@pytest.mark.anyio
async def test_weights_do_not_matter_when_everything_is_used(isolated):
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        a = await call(s, "analyze_data", {"session_id": "e"})
        n = a["dataset"]["n_candidates"]
        await confirm(s, "e", n, a["run_id"], weights="3,1,1,1")
        sel = await call(s, "select_demos", {"budget": n, "weights": "3,1,1,1", "session_id": "e"})
    assert sel["all_selected"] and not sel["custom_weights"] and sel["evidence"]["status"] == "all"


@pytest.mark.anyio
async def test_relay_preview_counts_changes_and_records_it(isolated, monkeypatch):
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        a = await call(s, "analyze_data", {"session_id": "v"})
    monkeypatch.setattr(web, "settings", dataclasses.replace(web.settings, runs_root=isolated / "runs", events_path=isolated / "events.jsonl"))
    c = TestClient(web.app)
    body = {"conversation_id": "v", "run_id": a["run_id"], "budget": 135, "weights": "3,1,1,1"}
    got = c.post("/api/preview", json=body).json()
    analysis = load(isolated / "runs" / a["run_id"] / "analysis.json")
    assert got == S.preview(analysis, 135, (3, 1, 1, 1))
    assert c.post("/api/preview", json={**body, "weights": "0,0,0,0"}).status_code == 400
    assert c.post("/api/preview", json={**body, "budget": 5000}).status_code == 400
    assert c.post("/api/preview", json={**body, "conversation_id": "other"}).status_code == 404
    assert c.post("/api/preview", json={**body, "run_id": "R-../x"}).status_code == 400
    assert not list((isolated / "runs").glob("*select*"))          # 미리 보기는 선별을 저장하지 않는다
    shown = [json.loads(x) for x in (isolated / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    seen = [e for e in shown if e["event"] == "preview"]
    assert len(seen) == 1 and seen[0]["weights"] == [3, 1, 1, 1] and seen[0]["changed"] == got["changed"]
