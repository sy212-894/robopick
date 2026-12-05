"""접수 점검(C2): 지원하지 않는 입력은 선별 전에 이유와 대안과 함께 막고, 지원하는 원본은 통과시킨다.

실행: python -m pytest tests/test_intake.py -q
"""
import dataclasses
import json
from pathlib import Path

import h5py
import pytest
from mcp.shared.memory import create_connected_server_and_client_session
from starlette.testclient import TestClient

from analysis import unsupported_inputs as U
from curation_tools import intake as I
from curation_tools import server as srv
from webapi import app as web

RAW = Path("C:/curation-data/raw")
SUPPORTED = ["can_mh_low_dim.hdf5", "square_mh_low_dim.hdf5", "lift_mh_low_dim.hdf5"]
EXPECTED = {"U1": "U1", "U2": "U2", "U3a": "U3", "U3b": "U3", "U3c": "U3", "U3d": "U3", "U4": "U4",
            "U5a": "U5", "U5b": "U5", "U5c": "U5"}
pytestmark = pytest.mark.skipif(not U.SOURCE.exists(), reason="Lift 데이터 파일 없음")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    return {uid: path for uid, _, path in U.make_files(out=tmp_path_factory.mktemp("inputs"))}


@pytest.mark.parametrize("uid", sorted(EXPECTED))
def test_unsupported_input_is_blocked_with_reason_and_alternative(files, uid):
    r = I.check(files[uid])
    assert r["supported"] is False
    assert EXPECTED[uid] in {p["code"] for p in r["problems"]}
    assert all(p["reason"] and p["alternative"] for p in r["problems"])
    # 안내 문장은 코드가 만든 것이고 파이썬 오류 문장이 아니다
    assert "Error" not in r["message_md"] and "Unable to" not in r["message_md"]
    assert r["problems"][0]["reason"] in r["message_md"] and r["problems"][0]["alternative"] in r["message_md"]


def test_missing_keys_are_named(files):
    text = lambda uid: " ".join(p["reason"] for p in I.check(files[uid])["problems"])
    assert "actions" in text("U3a") and "env_args" in text("U3b") and "num_samples" in text("U3c")
    assert "robot0_eef_quat" in text("U3d") and "robot0_gripper_qpos" in text("U3d")
    assert "Sawyer" in text("U1") and "14" in text("U4")


@pytest.mark.parametrize("name", SUPPORTED)
def test_supported_originals_pass(name):
    if not (RAW / name).exists():
        pytest.skip("데이터 파일 없음")
    r = I.check(RAW / name)
    assert r["supported"] is True and r["problems"] == [] and r["warnings"] == []
    assert r["info"]["robots"] == ["Panda"] and r["info"]["action_dim"] == 7


def edited(tmp_path, edit, n=20):
    p = U.base_copy(U.SOURCE, tmp_path / "x.hdf5", n)
    with h5py.File(p, "a") as f:
        edit(f)
    return p


def set_env(f, **kw):
    env = json.loads(f["data"].attrs["env_args"])
    env.update(kw)
    f["data"].attrs["env_args"] = json.dumps(env)


@pytest.mark.parametrize("env", ["TwoArmTransport", "ToolHang"])
def test_unsupported_task_is_blocked(tmp_path, env):
    r = I.check(edited(tmp_path, lambda f: set_env(f, env_name=env)))
    assert r["supported"] is False and "TASK" in {p["code"] for p in r["problems"]}


def test_unknown_task_passes_with_warning(tmp_path):
    r = I.check(edited(tmp_path, lambda f: set_env(f, env_name="MyTask")))
    assert r["supported"] is True and "근거 없음" in r["warnings"][0]


def test_too_few_demos_is_blocked(tmp_path):
    r = I.check(edited(tmp_path, lambda f: None, n=5))
    assert r["supported"] is False and "FEW" in {p["code"] for p in r["problems"]}


def test_problem_in_a_later_demo_is_found(tmp_path):
    def edit(f):
        del f["data/demo_19/actions"]
    r = I.check(edited(tmp_path, edit))
    assert r["supported"] is False and "actions" in r["problems"][0]["reason"]


@pytest.mark.parametrize("bad", ["not json", json.dumps([1]), json.dumps({"env_name": "Lift", "env_kwargs": {}})])
def test_unreadable_env_args(tmp_path, bad):
    r = I.check(edited(tmp_path, lambda f: f["data"].attrs.__setitem__("env_args", bad)))
    assert r["supported"] is False and "U3" in {p["code"] for p in r["problems"]}


@pytest.mark.anyio
async def test_blocked_file_never_reaches_analysis(files, tmp_path, monkeypatch):
    up = tmp_path / "up"
    up.mkdir()
    (up / "robot.hdf5").write_bytes(files["U1"].read_bytes())
    monkeypatch.setattr(srv, "UPLOAD_ROOT", up)
    monkeypatch.setattr(srv, "RUNS_ROOT", tmp_path / "runs")
    monkeypatch.setattr(srv, "EVENTS_PATH", tmp_path / "events.jsonl")
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        async def call(name, args):
            res = await s.call_tool(name, args)
            assert not res.isError, res.content
            return json.loads(res.content[0].text)
        c = await call("check_input", {"file_name": "robot.hdf5", "session_id": "c1"})
        a = await call("analyze_data", {"file_name": "robot.hdf5", "session_id": "c1"})
        p = await call("pending_analysis", {"session_id": "c1"})
        sel = await s.call_tool("select_demos", {"session_id": "c1"})
    assert c["supported"] is False and a["status"] == "unsupported" and a.get("run_id") is None
    assert p["status"] == "unsupported" and "Sawyer" in p["message_md"]
    assert sel.isError and not (tmp_path / "runs").exists()
    ev = [json.loads(l) for l in (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [e["supported"] for e in ev if e["event"] == "intake"] == [False, False]


@pytest.mark.parametrize("uid", sorted(EXPECTED))
def test_upload_tells_reason_and_alternative(files, uid, tmp_path, monkeypatch):
    monkeypatch.setattr(web, "settings", dataclasses.replace(web.settings, upload_root=tmp_path / "up"))
    r = TestClient(web.app).post("/api/data", params={"name": files[uid].name}, content=files[uid].read_bytes())
    body = r.json()
    if r.status_code == 200:
        assert body["support"]["supported"] is False and body["support"]["problems"][0]["alternative"]
    else:
        assert "대안" in body["detail"] and "robomimic" in body["detail"]


def test_support_table_matches_rules():
    doc = TestClient(web.app).get("/api/support").json()
    assert [g["key"] for g in doc["groups"]] == ["yes", "partial", "no", "unknown"]
    assert all(g["rows"] for g in doc["groups"])
    assert doc == I.support()
    no = " ".join(r["item"] + r["detail"] for r in doc["groups"][2]["rows"])
    assert "Panda" in no and "Transport" in no and "Tool Hang" in no and "LeRobot" in no


def _group_instead_of(key):
    def edit(f):
        del f["data/demo_0"][key]
        f["data/demo_0"].create_group(key)
    return edit


def _obs_is_a_value(f):
    del f["data/demo_0/obs"]
    f["data/demo_0"].create_dataset("obs", data=[1.0])


@pytest.mark.parametrize("edit", [_group_instead_of("actions"), _group_instead_of("obs/object"), _obs_is_a_value,
                                  lambda f: set_env(f, env_kwargs={"robots": 5})],
                         ids=["actions_group", "object_group", "obs_value", "robots_number"])
def test_malformed_file_is_blocked_without_crashing(tmp_path, edit):
    r = I.check(edited(tmp_path, edit))
    assert r["supported"] is False and r["problems"] and "Error" not in r["message_md"]
