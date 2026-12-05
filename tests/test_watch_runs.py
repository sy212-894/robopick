"""Kaggle 실행 알림 (specs/07_memory 7-1). 가짜 상태와 시각으로 확인한다."""
import datetime as dt
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("watch_runs", Path(__file__).resolve().parent.parent / "hermes" / "watch_runs.py")
W = importlib.util.module_from_spec(spec)
spec.loader.exec_module(W)

T0 = dt.datetime(2026, 12, 6, 0, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))
CONFIG = {"report_every_min": 20, "rules": [{"path": "C:/x/rules.md", "sha256": "aaa"}],
          "groups": [{"key": "b1", "label": "B1 Square", "total": 3, "done_before": 1, "card": "t_1"}],
          "runs": [{"kernel": "u/s2", "label": "Square 시드 2", "group": "b1", "started": T0.isoformat()},
                   {"kernel": "u/s3", "label": "Square 시드 3", "group": "b1", "started": T0.isoformat()}]}
OK = {"C:/x/rules.md": "aaa"}


def tick(state, minute, s2, s3, hashes=OK):
    return W.evaluate(CONFIG, {"u/s2": s2, "u/s3": s3}, hashes, state, T0 + dt.timedelta(minutes=minute))


def test_interim_report_every_20_minutes():
    out, st = tick({}, 10, "RUNNING", "QUEUED")
    assert out[0] == "[중간 보고] 00:10" and "Square 시드 2: 실행 중, 올린 지 10분" in out and "Square 시드 3: 대기 중, 올린 지 10분" in out
    out, st = tick(st, 20, "RUNNING", "RUNNING")
    assert out == []                                   # 10분 뒤 확인은 조용히
    out, st = tick(st, 29, "RUNNING", "RUNNING")       # 예약 실행이 조금 일러도 20분 보고
    assert out[0].startswith("[중간 보고]")


def test_complete_and_error_alert_once_then_silent():
    _, st = tick({}, 10, "RUNNING", "RUNNING")
    out, st = tick(st, 20, "COMPLETE", "RUNNING")
    assert len(out) == 1 and out[0].startswith("[완료] Square 시드 2")
    out, st = tick(st, 30, None, "ERROR")              # 끝난 시드 2는 다시 보지 않는다
    assert out[0].startswith("[막힘] Square 시드 3: 오류로 멈춤") and out[-1].startswith("감시하던 실행이 모두 끝났습니다")
    assert not any(x.startswith("[중간 보고]") for x in out)
    assert tick(st, 90, None, None)[0] == []


def test_stuck_queue_and_long_run_once():
    _, st = tick({}, 10, "RUNNING", "QUEUED")
    out, st = tick(st, 61, "RUNNING", "QUEUED")
    assert sum(x.startswith("[막힘] Square 시드 3") for x in out) == 1
    out, st = tick(st, 181, "RUNNING", "QUEUED")
    assert any(x.startswith("[주의] Square 시드 2") for x in out) and not any(x.startswith("[막힘]") for x in out)
    out, st = tick(st, 191, "RUNNING", "QUEUED")
    assert out == []


def test_three_failures_and_recovery():
    st = {}
    for i, m in enumerate((10, 20, 30, 40)):
        out, st = tick(st, m, None, "RUNNING")
        assert sum("연속 읽지 못했습니다" in x for x in out) == (1 if i == 2 else 0)
    _, st = tick(st, 50, "RUNNING", "RUNNING")
    assert not any(k.startswith("fail:") for k in st["sent"])


def test_rule_file_change_once_even_without_runs():
    out, st = tick({}, 10, "COMPLETE", "COMPLETE", {"C:/x/rules.md": "bbb"})
    assert out[0].startswith("[주의] 규칙 파일이 바뀌었습니다: rules.md")
    out, st = tick(st, 20, None, None, {"C:/x/rules.md": "bbb"})
    assert out == []
    out, _ = tick(st, 30, None, None, {"C:/x/rules.md": None})
    assert "없습니다" in out[0]


def test_cards_follow_progress():
    _, st = tick({}, 10, "RUNNING", "RUNNING")
    assert W.card_updates(CONFIG, st) == [("comment", "t_1", "B1 Square: 학습 시드 1/3 완료")]
    assert W.card_updates(CONFIG, st) == []
    _, st = tick(st, 20, "COMPLETE", "COMPLETE")
    assert [a for a, *_ in W.card_updates(CONFIG, st)] == ["comment", "complete"]
    _, bad = tick({}, 10, "ERROR", "RUNNING")
    assert [a for a, *_ in W.card_updates(CONFIG, bad)] == ["comment", "block"]


def test_run_once_writes_state_and_never_the_rules(tmp_path, monkeypatch):
    rules = tmp_path / "rules.md"
    rules.write_text("규칙", encoding="utf-8")
    config = {**CONFIG, "kaggle": ["x"], "groups": [], "rules": [{"path": str(rules), "sha256": W.sha256(str(rules))}]}
    (tmp_path / "config.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(W, "kaggle_status", lambda cmd, kernel: "COMPLETE")
    before = rules.read_bytes()
    out = W.run_once(tmp_path / "config.json", T0 + dt.timedelta(minutes=10))
    assert "[완료] Square 시드 2" in out and rules.read_bytes() == before and (tmp_path / "state.json").exists()
    assert W.run_once(tmp_path / "config.json", T0 + dt.timedelta(minutes=20)) == ""
