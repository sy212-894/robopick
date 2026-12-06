"""10단계 C7: 공개 모드 검사(webapi/guard.py) 시험. 규칙은 specs/10_deploy/requirements.md."""
import dataclasses

import pytest
from starlette.testclient import TestClient

from webapi import app as A
from webapi import guard

CODE = "test-code-123"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ROBOPICK_PUBLIC", "1")
    monkeypatch.setenv("ROBOPICK_ACCESS_CODE", CODE)
    monkeypatch.delenv("ROBOPICK_RATE_PER_MIN", raising=False)
    monkeypatch.delenv("ROBOPICK_DAILY_MAX", raising=False)
    monkeypatch.setattr(A, "settings", dataclasses.replace(A.settings, dify_api_key="", runs_root=tmp_path,
                                                          events_path=tmp_path / "e.jsonl", upload_root=tmp_path))
    guard.reset()
    return TestClient(A.app)


def login(c, code=CODE):
    return c.post("/api/login", json={"code": code})


def test_public_mode_off_changes_nothing(tmp_path, monkeypatch):
    monkeypatch.delenv("ROBOPICK_PUBLIC", raising=False)
    monkeypatch.setattr(A, "settings", dataclasses.replace(A.settings, runs_root=tmp_path, events_path=tmp_path / "e.jsonl"))
    c = TestClient(A.app)
    assert c.get("/api/public").json() == {"public": False}
    assert c.get("/api/runs").status_code == 200  # 코드 없이 열려 있다 (지금 동작 그대로)
    assert c.post("/api/data?name=x.hdf5", content=b"").status_code != 403


def test_api_needs_code(client):
    assert client.get("/api/support").status_code == 401
    assert client.get("/api/health").status_code == 401
    assert client.post("/api/chat", json={"query": "안녕"}).status_code == 401


def test_wrong_code_is_refused_and_right_code_passes(client):
    assert login(client, "wrong").status_code == 401
    assert client.get("/api/support").status_code == 401
    assert login(client).status_code == 200
    assert "rp_access" in client.cookies
    assert client.get("/api/support").status_code == 200  # 쿠키로 통과


def test_header_code_works_for_scripts(client):
    assert client.get("/api/support", headers={"X-Access-Code": CODE}).status_code == 200
    assert client.get("/api/support", headers={"X-Access-Code": "nope"}).status_code == 401


def test_public_info_is_open_and_reports_auth(client):
    r = client.get("/api/public").json()
    assert r["public"] is True and r["authed"] is False and "AI가 만든 답" in r["notice"]
    login(client)
    assert client.get("/api/public").json()["authed"] is True


def test_missing_code_setting_fails_closed(client, monkeypatch):
    monkeypatch.setenv("ROBOPICK_ACCESS_CODE", "")
    assert client.get("/api/support").status_code == 503
    assert login(client, "").status_code == 503
    assert client.get("/api/public").json()["authed"] is False


@pytest.mark.parametrize("method,path", [("GET", "/api/runs"), ("POST", "/api/data?name=a.hdf5"), ("POST", "/api/results/abc")])
def test_risky_features_are_off_in_public_mode(client, method, path):
    login(client)
    assert client.request(method, path, content=b"{}").status_code == 403


def test_run_detail_and_kit_stay_open_after_login(client):
    login(client)
    assert client.get("/api/runs/does-not-exist").status_code != 403


def test_minute_limit_per_ip(client, monkeypatch):
    monkeypatch.setenv("ROBOPICK_RATE_PER_MIN", "3")
    login(client)
    codes = [client.post("/api/approve", json={}).status_code for _ in range(5)]
    assert codes[:3] != [429] * 3 and 429 in codes[3:]
    other = client.post("/api/approve", json={}, headers={"cf-connecting-ip": "9.9.9.9"})
    assert other.status_code != 429  # 다른 주소는 따로 센다


def test_daily_limit_on_chat(client, monkeypatch):
    monkeypatch.setenv("ROBOPICK_DAILY_MAX", "2")
    monkeypatch.setenv("ROBOPICK_RATE_PER_MIN", "100")
    login(client)
    codes = [client.post("/api/chat", json={"query": "q"}).status_code for _ in range(4)]
    assert codes[2:] == [429, 429] and 429 not in codes[:2]


def test_login_attempts_are_limited(client):
    codes = [login(client, "bad").status_code for _ in range(7)]
    assert codes[:5] == [401] * 5 and codes[5:] == [429, 429]


def test_static_screen_is_not_blocked(client, tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<!doctype html>", encoding="utf-8")
    monkeypatch.setattr(A, "settings", dataclasses.replace(A.settings, web_dist=tmp_path))
    assert client.get("/select").status_code == 200  # 코드 입력 화면을 보여야 하므로


def test_no_secret_in_public_answers(client):
    login(client)
    body = client.get("/api/public").text + client.get("/api/support").text
    assert CODE not in body
