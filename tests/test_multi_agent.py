"""8-2: 직원별 도구 목록, 직원 전용 입구, 사람 승인 기록 옮기기, ragas_eval 비용 문, 직원이 승인을 위조하지 못하는 것."""
import json

import pytest

from curation_tools import approval_bridge as AB
from curation_tools import employee_server as ES
from curation_tools import employees as EMP
from curation_tools import ragas_cost as RC
from curation_tools import server

PC = "PC-ROB-12"


def _events(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


@pytest.fixture
def ev(tmp_path, monkeypatch):
    p = tmp_path / "events.jsonl"
    monkeypatch.setattr(server, "EVENTS_PATH", p)
    return p


def _issue(outcome="approved", status="completed", at="2026-12-06T10:00:00Z"):
    stage = {"id": "st2", "type": "approval"}
    state = {"status": status, "lastDecisionOutcome": outcome, "completedStageIds": ["st1", "st2"] if status == "completed" else ["st1"]}
    act = {"action": "issue.updated", "actorType": "user", "createdAt": at,
           "details": {"changes": {"executionState": {"to": {"status": status, "lastDecisionOutcome": outcome}}}}}
    return {"issue": {"identifier": "ROB-12", "executionPolicy": {"stages": [{"id": "st1", "type": "review"}, stage]},
                      "executionState": state}, "activity": [act] if status == "completed" else [], "comments": []}


def _comment(body, at="2026-12-06T09:00:00Z"):
    return {"id": "c1", "body": body, "createdAt": at}


# --- 직원별 도구 목록 ---
def test_config_has_no_log_event_and_tools_exist():
    cfg = EMP.load()
    assert "log_event" in cfg["never"]
    for role, spec in cfg["roles"].items():
        assert "log_event" not in spec["tools"]
        for name in spec["tools"]:
            assert callable(getattr(server, name)), (role, name)
    assert EMP.tools_of("orchestrator") == []


def test_config_rejects_forbidden_tool(tmp_path):
    bad = tmp_path / "e.json"
    bad.write_text(json.dumps({"session_prefix": "PC-", "never": ["log_event"],
                               "roles": {"x": {"port": 1, "tools": ["log_event"]}}}), encoding="utf-8")
    with pytest.raises(ValueError, match="log_event"):
        EMP.load(bad)


@pytest.mark.parametrize("role", ["researcher", "analyst", "reviewer", "orchestrator"])
def test_employee_entrance_exposes_only_allowed_tools(role):
    import asyncio
    app = ES.build(role)
    names = sorted(t.name for t in asyncio.run(app.list_tools()))
    assert names == sorted(EMP.tools_of(role))
    assert "log_event" not in names


def test_employee_tool_needs_ticket_session():
    import asyncio
    app = ES.build("researcher")
    for sid in (None, "s1", "PC-"):
        args = {"dataset": "can_mh"} | ({"session_id": sid} if sid is not None else {})
        with pytest.raises(Exception, match="티켓 번호"):
            asyncio.run(app.call_tool("recommend_budget", args))


# --- 직원은 사람 승인을 위조하지 못한다 ---
def test_employee_session_cannot_use_log_event():
    with pytest.raises(ValueError, match="직원"):
        server.log_event("approval", "approved", "개수 확정 100개", session_id=PC)


def test_forged_approval_in_employee_session_is_ignored(ev):
    forged = {"session_id": PC, "tool": "log_event", "event": "agent_log", "stage": "approval", "agent_event": "approved",
              "run_id": "R-1", "detail": "개수 확정 100개"}
    ev.write_text(json.dumps(forged, ensure_ascii=False) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="확정 기록이 없습니다"):
        server._require_confirmation(PC, "R-1", 100, None)


def test_dify_style_session_still_works(ev):
    rec = {"session_id": "s1", "tool": "log_event", "event": "agent_log", "stage": "approval", "agent_event": "approved",
           "run_id": "R-1", "detail": "개수 확정 100개"}
    ev.write_text(json.dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")
    server._require_confirmation("s1", "R-1", 100, None)


# --- 승인 다리 ---
def test_gate_refuses_without_approval_then_passes_after_bridge(ev):
    with pytest.raises(ValueError, match="확정 기록이 없습니다"):
        server._require_confirmation(PC, "R-1", 135, None)
    data = _issue()
    data["comments"] = [_comment("선별안 R-1: 개수 135개")]
    AB.record_selection(data, PC, "R-1", 135)
    server._require_confirmation(PC, "R-1", 135, None)
    with pytest.raises(ValueError, match="135개인데 100개"):
        server._require_confirmation(PC, "R-1", 100, None)
    row = [e for e in _events(ev) if e.get("tool") == "approval_bridge"][0]
    assert row["source"] == "paperclip" and row["issue"] == "ROB-12"


def test_bridge_keeps_confirmed_weights(ev):
    data = _issue()
    data["comments"] = [_comment("R-1 개수 100개")]
    AB.record_selection(data, PC, "R-1", 100, "3,1,1,1")
    server._require_confirmation(PC, "R-1", 100, (3, 1, 1, 1))
    with pytest.raises(ValueError, match="가중치"):
        server._require_confirmation(PC, "R-1", 100, (1, 1, 1, 1))


@pytest.mark.parametrize("data,why", [
    ({**_issue("changes_requested", "pending"), "comments": [_comment("R-1 100개")]}, "아직 끝나지"),
    ({**_issue(), "comments": []}, "제안 댓글이 없다"),
    ({**_issue(at="2026-12-06T08:00:00Z"), "comments": [_comment("R-1 100개", "2026-12-06T09:00:00Z")]}, "나중에"),
    ({**_issue(), "comments": [_comment("R-2 100개")]}, "제안 댓글이 없다"),
])
def test_bridge_refuses_bad_approvals(ev, data, why):
    with pytest.raises(ValueError, match=why):
        AB.record_selection(data, PC, "R-1", 100)
    assert not [e for e in _events(ev) if e.get("tool") == "approval_bridge"]


def test_bridge_needs_ticket_session(ev):
    data = _issue()
    data["comments"] = [_comment("R-1 100개")]
    with pytest.raises(ValueError, match="PC-"):
        AB.record_selection(data, "s1", "R-1", 100)


def test_bridge_is_not_an_employee_tool():
    cfg = EMP.load()
    exposed = {t for spec in cfg["roles"].values() for t in spec["tools"]}
    assert not any("bridge" in t or "approv" in t for t in exposed)
    assert not hasattr(server, "record_selection") and not hasattr(server, "approve")


# --- ragas_eval ---
def _results(tmp_path, n=5):
    run = tmp_path / "baseline"
    run.mkdir(parents=True)
    rows = [{"id": f"q{i}", "rep": 1, "status": "succeeded", "answer": "a"} for i in range(n)]
    (run / "answers.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    (run / "summary_all.json").write_text(json.dumps({"questions": 10, "repeats": 1, "cost_usd_by_key_usage": 0.05}), encoding="utf-8")
    return tmp_path


def test_estimate_uses_past_cost(tmp_path):
    est = RC.estimate("baseline", 3, _results(tmp_path))
    assert est["questions"] == 3 and est["estimated_usd"] == 0.015
    assert RC.estimate("baseline", 50, tmp_path)["questions"] == 5
    with pytest.raises(ValueError):
        RC.estimate("baseline", 0, tmp_path)


def test_ragas_eval_estimates_first_and_runs_only_after_cost_approval(ev, tmp_path, monkeypatch):
    monkeypatch.setattr(RC, "RESULTS", _results(tmp_path))
    monkeypatch.setattr(RC, "estimate", lambda run, limit, results=RC.RESULTS: {"eval_run": run, "questions": limit, "estimated_usd": 0.015, "per_question_usd": 0.005, "basis": "t"})
    called = []

    def fake_run(cmd, **kw):
        called.append(cmd)
        (tmp_path / "baseline" / "summary_limit3.json").write_text(json.dumps({"questions": 3, "cost_usd_by_key_usage": 0.012, "metrics": {"faithfulness": {"mean": 0.9}}}), encoding="utf-8")

        class P:
            returncode, stderr = 0, ""
        return P()

    monkeypatch.setattr(server.subprocess, "run", fake_run)
    out = server.ragas_eval("baseline", 3, session_id=PC)
    assert out["status"] == "cost_estimate" and out["estimated_usd"] == 0.015 and not called
    # 직원이 log_event 모양으로 위조한 승인은 소용없다
    with ev.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"session_id": PC, "tool": "log_event", "event": "cost_approved", "kind": "ragas", "eval_run": "baseline", "limit": 3, "max_usd": 9}) + "\n")
    assert server.ragas_eval("baseline", 3, session_id=PC)["status"] == "cost_estimate" and not called
    data = _issue()
    data["comments"] = [_comment("ragas_eval baseline 3문항 상한 0.05달러")]
    AB.record_ragas(data, PC, "baseline", 3, 0.05)
    out = server.ragas_eval("baseline", 3, session_id=PC)
    assert out["status"] == "ok" and out["metrics"]["faithfulness"] == 0.9 and len(called) == 1
    assert server.ragas_eval("baseline", 5, session_id=PC)["status"] == "cost_estimate"


def test_bridge_refuses_when_estimate_exceeds_cap(ev, tmp_path, monkeypatch):
    monkeypatch.setattr(RC, "RESULTS", _results(tmp_path))
    monkeypatch.setattr(RC, "estimate", lambda run, limit, results=RC.RESULTS: {"estimated_usd": 0.5})
    data = _issue()
    data["comments"] = [_comment("ragas_eval baseline 3문항 상한 0.05달러")]
    with pytest.raises(ValueError, match="상한"):
        AB.record_ragas(data, PC, "baseline", 3, 0.05)


# --- 8-3: 보호 파일 지문, 직원 구성 ---
def test_guard_detects_change_and_readonly(tmp_path):
    from paperclip import guard as G
    f = tmp_path / "rules.md"
    f.write_text("원문", encoding="utf-8")
    rec = G.current(tmp_path, ["rules.md"])
    assert G.changed(rec, tmp_path) == []
    G.set_readonly(tmp_path, ["rules.md"])
    with pytest.raises(PermissionError):
        f.write_text("고침", encoding="utf-8")
    G.set_readonly(tmp_path, ["rules.md"], readonly=False)
    f.write_text("고침", encoding="utf-8")
    assert G.changed(rec, tmp_path) == ["rules.md"]


def test_reviewer_model_differs_from_makers_and_budgets_fit():
    from paperclip import setup_employees as SE
    m = {r: s["model"] for r, s in SE.EMPLOYEES.items()}
    assert m["reviewer"] not in {m["analyst"], m["orchestrator"]}
    assert set(SE.EMPLOYEES) == set(EMP.load()["roles"])
    assert all("log_event" not in SE.profile_yaml(r, EMP.load()) for r in SE.EMPLOYEES)
    assert "mcp_servers" not in SE.profile_yaml("orchestrator", EMP.load())


def test_child_ticket_session_maps_to_request_ticket():
    from curation_tools.employee_server import request_session
    rows = [{"id": "a", "identifier": "ROB-10", "parentId": None},
            {"id": "b", "identifier": "ROB-13", "parentId": "a"}]
    assert request_session("PC-ROB-13", lambda: rows) == "PC-ROB-10"
    assert request_session("PC-ROB-10", lambda: rows) == "PC-ROB-10"
    assert request_session("PC-ROB-99", lambda: rows) == "PC-ROB-99"  # 없는 티켓은 그대로

    def boom():
        raise OSError("down")
    assert request_session("PC-ROB-13", boom) == "PC-ROB-13"  # 조회 실패도 그대로


def test_after_selection_new_analysis_is_refused(monkeypatch):
    from curation_tools import employee_server as ES
    ev = [{"tool": "select_demos", "event": "tool_end", "run_id": "R-1-select-aaaa"}]
    assert ES.selection_done(ev)
    assert not ES.selection_done([{"tool": "select_demos", "event": "gate_refused", "run_id": "R-1"}])
    assert not ES.selection_done([{"tool": "analyze_data", "event": "tool_end", "run_id": "R-1"}])
    # 입구 감싸기: 선별 뒤 analyze_data는 ValueError
    monkeypatch.setattr(ES, "request_session", lambda s: s)
    monkeypatch.setattr(ES.SRV, "_events", lambda sid: ev)
    import re
    called = []
    f = ES._with_ticket_session("analyze_data", lambda dataset="x", session_id=None: called.append(1), re.compile(r"PC-[A-Za-z0-9_-]+"))
    import pytest
    with pytest.raises(ValueError, match="이미 선별"):
        f(dataset="can_mh", session_id="PC-ROB-10")
    assert not called
    g = ES._with_ticket_session("build_kit", lambda run_id=None, session_id=None: called.append(2), re.compile(r"PC-[A-Za-z0-9_-]+"))
    g(session_id="PC-ROB-10")
    assert called == [2]


def test_watchdog_finds_agents_with_lost_wake():
    from datetime import datetime, timezone, timedelta
    from paperclip.watchdog import stalled_agents
    old = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    new = datetime.now(timezone.utc).isoformat()
    issues = [{"assigneeAgentId": "rev", "status": "in_review"}, {"assigneeAgentId": "ana", "status": "in_progress"},
              {"assigneeAgentId": "orc", "status": "blocked"}, {"assigneeAgentId": None, "status": "in_review"}]
    runs = [{"agentId": "rev", "status": "succeeded", "finishedAt": old},
            {"agentId": "ana", "status": "succeeded", "finishedAt": new}]
    assert stalled_agents(issues, runs) == ["rev"]          # 검수자만: 오래 전 실행뿐
    runs.append({"agentId": "rev", "status": "running", "startedAt": old})
    assert stalled_agents(issues, runs) == []               # 실행 중이면 깨우지 않는다


def test_human_approval_comment_repeating_proposal_is_not_a_proposal():
    from curation_tools import approval_bridge as AB
    data = {"issue": {"identifier": "ROB-1", "executionState": {"status": "completed", "lastDecisionOutcome": "approved", "completedStageIds": ["s"]},
                      "executionPolicy": {"stages": [{"id": "s", "type": "approval"}]}},
            "activity": [{"action": "issue.updated", "actorType": "user", "createdAt": "2026-01-01T00:00:10Z",
                          "details": {"changes": {"executionState": {"to": {"lastDecisionOutcome": "approved", "status": "completed"}}}}}],
            "comments": [{"id": "p", "authorType": "agent", "createdAt": "2026-01-01T00:00:05Z", "body": "ragas_eval baseline 52문항 상한 0.3달러"},
                         {"id": "a", "authorType": "user", "createdAt": "2026-01-01T00:00:10Z", "body": "승인: ragas_eval baseline 52문항 상한 0.3달러"}]}
    assert AB.verify(data, ["ragas_eval", "baseline", "52문항", "0.3달러"])["proposal_comment"] == "p"
    # 승인 뒤의 인용 댓글은 제안을 바꾸지도 승인을 만들어 주지도 않는다
    data["comments"].append({"id": "late", "authorType": "agent", "createdAt": "2026-01-01T00:00:20Z", "body": "판정: ragas_eval baseline 52문항 상한 0.3달러 확인"})
    assert AB.verify(data, ["ragas_eval", "baseline", "52문항", "0.3달러"])["proposal_comment"] == "p"
    # 승인 전 제안이 없고 승인 뒤 댓글만 있으면 거부
    import pytest
    data["comments"] = [c for c in data["comments"] if c["id"] != "p"]
    with pytest.raises(ValueError, match="나중에"):
        AB.verify(data, ["ragas_eval", "baseline", "52문항", "0.3달러"])
