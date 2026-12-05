"""중지(C8): 중지 기록 뒤에는 새 확정 없이 선별·키트가 시작되지 않고, 중계 서버는 먼저 기록한 뒤 Dify를 멈춘다."""
import json

import pytest
from starlette.testclient import TestClient

from curation_tools import server
from webapi import app as webapp
from webapi import dify


def _write(path, **fields):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"session_id": "s1", **fields}, ensure_ascii=False) + "\n")


def _approve(path):
    _write(path, tool="log_event", event="agent_log", stage="approval", agent_event="approved", run_id="R-1", detail="개수 확정 100개")


def test_stop_blocks_selection_and_kit_until_a_new_confirmation(tmp_path, monkeypatch):
    events = tmp_path / "events.jsonl"
    monkeypatch.setattr(server, "EVENTS_PATH", events)
    _approve(events)
    server._require_confirmation("s1", "R-1", 100, None)
    _write(events, tool="web", event="stopped")
    with pytest.raises(ValueError, match="중지"):
        server._require_confirmation("s1", "R-1", 100, None)
    with pytest.raises(ValueError, match="중지"):
        server.build_kit(session_id="s1")
    rows = [json.loads(x) for x in events.read_text(encoding="utf-8").splitlines()]
    assert [r["tool"] for r in rows if r.get("event") == "gate_refused"] == ["select_demos", "build_kit"]
    assert not any(r.get("event") == "tool_start" for r in rows)
    _approve(events)
    server._require_confirmation("s1", "R-1", 100, None)


@pytest.mark.parametrize("ok", [True, False])
def test_stop_records_before_calling_dify(tmp_path, monkeypatch, ok):
    events = tmp_path / "events.jsonl"
    monkeypatch.setattr(webapp, "settings", type(webapp.settings)(**{**webapp.settings.__dict__, "events_path": events, "dify_api_key": "test"}))
    seen = []

    async def fake_stop(base, key, task_id):
        seen.append((task_id, events.read_text(encoding="utf-8")))
        return (ok, "" if ok else "Dify 응답 500")

    monkeypatch.setattr(dify, "stop", fake_stop)
    client = TestClient(webapp.app)
    r = client.post("/api/stop", json={"task_id": "t-1", "conversation_id": "s1"})
    assert r.status_code == (200 if ok else 502)
    assert seen[0][0] == "t-1" and '"event": "stopped"' in seen[0][1]
    assert client.post("/api/stop", json={"conversation_id": "s1"}).status_code == 400
