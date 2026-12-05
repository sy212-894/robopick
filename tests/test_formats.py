"""5-4: 진단만 하는 새 형식의 목록, 화면 API, 접수 점검 (작은 시험 파일)."""
import dataclasses
import json
import shutil

import pytest
from starlette.testclient import TestClient

from curation_tools import formats, intake
from tests.test_libero import make
from webapi import app as web


@pytest.fixture
def raw(tmp_path):
    (tmp_path / "libero_sample").mkdir()
    make(tmp_path / "libero_sample" / "cup_demo.hdf5", [30, 20, 25])
    broken = tmp_path / "lerobot_broken" / "meta"
    broken.mkdir(parents=True)
    (broken / "info.json").write_text(json.dumps({"codebase_version": "v2.1"}), encoding="utf-8")
    return tmp_path


def test_listing_keeps_unreadable_data_with_reason(raw):
    rows = {r["id"]: r for r in formats.listing(raw)}
    assert rows["cup_demo"]["n_demos"] == 3 and rows["cup_demo"]["error"] is None
    assert "v3" in rows["lerobot_broken"]["error"]


def test_korean_name_falls_back_to_the_files_own_words(raw, monkeypatch):
    plain = formats.detail(raw, "cup_demo")
    assert plain["name"] == (plain["task"] or "cup_demo")
    monkeypatch.setitem(formats.NAMES, "cup_demo", "컵 놓기")
    assert formats.detail(raw, "cup_demo")["name"] == "컵 놓기"
    assert {r["id"]: r["name"] for r in formats.listing(raw)}["cup_demo"] == "컵 놓기"


def test_web_api(raw, monkeypatch):
    monkeypatch.setattr(web, "settings", dataclasses.replace(web.settings, raw_root=raw))
    c = TestClient(web.app)
    assert [s["id"] for s in c.get("/api/formats").json()["sources"]] == ["lerobot_broken", "cup_demo"]
    d = c.get("/api/formats/cup_demo").json()
    assert len(d["reference_order"]) == 3 and "근거 없음" in d["notice"]
    assert c.get("/api/formats/lerobot_broken").status_code == 422
    assert c.get("/api/formats/nothing").status_code == 404
    assert c.get("/api/formats/..").status_code in (404, 200) and "reference_order" not in c.get("/api/formats/%2e%2e").text


def test_uploaded_libero_is_diagnosed_but_not_selectable(raw, tmp_path, monkeypatch):
    f = raw / "libero_sample" / "cup_demo.hdf5"
    r = intake.check(f)
    assert r["supported"] is False and [p["code"] for p in r["problems"]] == ["LIBERO"]
    assert "진단만" in r["message_md"] and "근거 없음" not in r["message_md"] and "참고 순서" in r["message_md"]
    monkeypatch.setattr(web, "settings", dataclasses.replace(web.settings, upload_root=tmp_path / "up"))
    body = TestClient(web.app).post("/api/data", params={"name": "cup_demo.hdf5"}, content=f.read_bytes()).json()
    assert body["support"]["supported"] is False and body["support"]["problems"][0]["code"] == "LIBERO"
