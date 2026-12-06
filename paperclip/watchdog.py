"""깨우기 유실 복구 (8-5 안정화). 일이 배정됐는데 그 직원의 실행이 한동안 없으면 직원을 깨운다.

Paperclip은 직원 실행이 "재배정 전에 취소"되면 다음 직원을 깨우는 신호를 잃는 일이 있다
(검수자가 배정된 채 14분 동안 실행되지 않았다). 이 스크립트가 주기적으로 보고 깨운다.
사람 승인 대기(사용자 배정)는 건드리지 않는다. 직원을 깨우기만 하고 티켓은 바꾸지 않는다.

실행: python -m paperclip.watchdog           (한 번 점검)
      python -m paperclip.watchdog --loop    (60초마다 계속)
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.request
from datetime import datetime, timezone

BASE = "http://127.0.0.1:3100/api"
COMPANY = "a33e9891-7fea-474d-b790-36ace15e6803"
IDLE_SECONDS = 150          # 이 시간 동안 그 직원의 실행이 없으면 유실로 본다
WAKE_COOLDOWN = 300         # 같은 직원을 이 시간 안에 다시 깨우지 않는다
ACTIVE = ("todo", "in_progress", "in_review")
_last_wake: dict[str, float] = {}


def _get(path: str):
    with urllib.request.urlopen(BASE + path, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def _post(path: str, body: dict):
    req = urllib.request.Request(BASE + path, method="POST", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def _age(ts: str) -> float:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(ts.replace("Z", "+00:00"))).total_seconds()


def stalled_agents(issues: list[dict], runs: list[dict], idle: float = IDLE_SECONDS) -> list[str]:
    """배정된 일이 있는데 최근 idle초 안에 시작·진행 중인 실행이 없는 직원 ID 목록."""
    waiting = {i["assigneeAgentId"] for i in issues if i.get("assigneeAgentId") and i["status"] in ACTIVE}
    busy, recent = set(), set()
    for r in runs:
        if r["status"] in ("queued", "running"):
            busy.add(r["agentId"])
        ts = r.get("finishedAt") or r.get("startedAt") or r.get("createdAt")
        if ts and _age(ts) < idle:
            recent.add(r["agentId"])
    return sorted(a for a in waiting if a not in busy and a not in recent)


def check_once() -> list[str]:
    issues = _get(f"/companies/{COMPANY}/issues")
    runs = _get(f"/companies/{COMPANY}/heartbeat-runs?limit=40")
    runs = runs if isinstance(runs, list) else runs.get("runs", [])
    woken = []
    for a in stalled_agents(issues, runs):
        if time.time() - _last_wake.get(a, 0) < WAKE_COOLDOWN:
            continue
        _post(f"/agents/{a}/wakeup", {"reason": "watchdog: 배정된 일이 있는데 실행이 없음"})
        _last_wake[a] = time.time()
        woken.append(a)
        print(time.strftime("%H:%M:%S"), "깨움", a[:8], flush=True)
    return woken


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    a = ap.parse_args()
    while True:
        try:
            check_once()
        except Exception as e:  # noqa: BLE001 - 감시는 죽지 않는다
            print("점검 실패:", e, flush=True)
        if not a.loop:
            break
        time.sleep(60)
