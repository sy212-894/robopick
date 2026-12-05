"""우리 근거 실험의 Kaggle 저장 실행을 지켜보고 알린다 (specs/07_memory, 7-1).

Hermes 예약 작업이 LLM 없이 10분마다 실행한다 (`hermes cron create ... --script watch_runs.py --no-agent`).
출력이 그대로 텔레그램으로 가고, 출력이 없으면 아무것도 가지 않는다. 읽기만 한다: 실행을 올리거나 내려받지 않고,
규칙 파일은 sha256(파일 지문)만 계산한다. 설정과 상태는 저장소 밖에 둔다.

  python watch_runs.py                                   # 한 번 확인 (예약 작업이 부르는 것)
  python watch_runs.py add <kernel> <이름> <묶음 키>       # 새로 올린 실행을 감시 목록에 넣는다
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

CONFIG = Path(os.environ.get("WATCH_CONFIG", "C:/curation-data/watch/config.json"))
REPORT_SLACK_MIN = 1          # 예약 실행이 몇 초씩 흔들려 20분 보고가 30분으로 밀리지 않게
QUEUE_LIMIT_MIN = 60
RUN_LIMIT_MIN = 180
FAIL_LIMIT = 3
FINAL = {"COMPLETE": "완료", "ERROR": "오류로 멈춤", "CANCEL_ACKNOWLEDGED": "취소됨", "CANCEL_REQUESTED": "취소됨"}
ACTIVE = {"RUNNING": "실행 중", "QUEUED": "대기 중"}


def _elapsed(started: str, now: dt.datetime) -> int:
    return max(0, int((now - dt.datetime.fromisoformat(started)).total_seconds() // 60))


def _dur(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    return f"{h}시간 {m}분" if h else f"{m}분"


def _key(run: dict) -> str:
    return f"{run['kernel']}@{run['started']}"  # 같은 노트북을 다시 올리면 새 실행으로 본다


def active_runs(config: dict, state: dict) -> list[dict]:
    return [r for r in config["runs"] if state.get("final", {}).get(_key(r)) is None]


def evaluate(config: dict, statuses: dict, hashes: dict, state: dict, now: dt.datetime) -> tuple[list[str], dict]:
    """(보낼 줄, 새 상태). statuses: kernel -> 상태 이름 또는 None(확인 실패). hashes: 규칙 파일 경로 -> sha256 또는 None."""
    state = json.loads(json.dumps(state))
    sent, final, fails = state.setdefault("sent", []), state.setdefault("final", {}), state.setdefault("fails", {})
    lines: list[str] = []

    def once(key: str, text: str) -> None:
        if key not in sent:
            sent.append(key)
            lines.append(text)

    for rule in config.get("rules", []):
        now_hash = hashes.get(rule["path"])
        if now_hash != rule["sha256"]:
            once(f"rule:{rule['path']}:{now_hash}",
                 f"[주의] 규칙 파일이 {'바뀌었습니다' if now_hash else '없습니다'}: {Path(rule['path']).name}. 직접 고친 것이 아니면 확인하세요")
    watching = active_runs(config, state)
    for r in watching:
        k, status, age = _key(r), statuses.get(r["kernel"]), _elapsed(r["started"], now)
        if status is None:
            fails[k] = fails.get(k, 0) + 1
            if fails[k] >= FAIL_LIMIT:
                once(f"fail:{k}", f"[주의] {r['label']}: Kaggle 상태를 {FAIL_LIMIT}번 연속 읽지 못했습니다")
            continue
        fails[k] = 0
        if f"fail:{k}" in sent:
            sent.remove(f"fail:{k}")
        if status in FINAL:
            final[k] = status
            tail = "결과 파일을 확인하세요" if status == "COMPLETE" else "Kaggle에서 로그를 확인하세요"
            once(f"end:{k}", f"[{'완료' if status == 'COMPLETE' else '막힘'}] {r['label']}: {FINAL[status]} (올린 지 {_dur(age)}). {tail}")
        elif status == "QUEUED" and age > QUEUE_LIMIT_MIN:
            once(f"queue:{k}", f"[막힘] {r['label']}: {_dur(age)}째 대기 중이라 시작하지 못했습니다")
        elif status == "RUNNING" and age > RUN_LIMIT_MIN:
            once(f"long:{k}", f"[주의] {r['label']}: 올린 지 {_dur(age)}이 지났는데 아직 실행 중입니다")

    still = active_runs(config, state)
    last = state.get("last_report")
    due = last is None or _elapsed(last, now) >= config.get("report_every_min", 20) - REPORT_SLACK_MIN
    if still and due:
        report = [f"[중간 보고] {now:%H:%M}"]
        for r in config["runs"]:
            k = _key(r)
            if k in final:
                report.append(f"{r['label']}: {FINAL[final[k]]}")
            else:
                s = statuses.get(r["kernel"])
                report.append(f"{r['label']}: {ACTIVE.get(s, s) if s else '상태 확인 실패'}, 올린 지 {_dur(_elapsed(r['started'], now))}")
        report.append(f"끝난 실행: {sum(1 for r in config['runs'] if _key(r) in final)}/{len(config['runs'])}")
        lines += ([""] if lines else []) + report
        state["last_report"] = now.isoformat()
    if watching and not still:
        lines.append("감시하던 실행이 모두 끝났습니다. 새 실행을 넣기 전까지 중간 보고는 없습니다")
        state["last_report"] = None
    return lines, state


def card_updates(config: dict, state: dict) -> list[tuple[str, str, str]]:
    """칸반 카드에 적을 것: (동작, 카드 id, 글). 진행이 바뀐 묶음만."""
    out = []
    for g in config.get("groups", []):
        if not g.get("card"):
            continue
        runs = [r for r in config["runs"] if r["group"] == g["key"]]
        ends = [state.get("final", {}).get(_key(r)) for r in runs]
        done = g.get("done_before", 0) + sum(e == "COMPLETE" for e in ends)
        bad = [r["label"] for r, e in zip(runs, ends) if e and e != "COMPLETE"]
        mark = f"{done}/{g['total']}:{','.join(bad)}"
        if state.setdefault("cards", {}).get(g["key"]) == mark:
            continue
        state["cards"][g["key"]] = mark
        text = f"{g['label']}: 학습 시드 {done}/{g['total']} 완료" + (f", 막힘: {', '.join(bad)}" if bad else "")
        out.append(("comment", g["card"], text))
        if bad:
            out.append(("block", g["card"], text))
        elif done >= g["total"]:
            out.append(("complete", g["card"], text))
    return out


def kaggle_status(command: list[str], kernel: str) -> str | None:
    try:
        p = subprocess.run([*command, "kernels", "status", kernel], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"KernelWorkerStatus\.(\w+)", p.stdout or "")
    return m.group(1) if p.returncode == 0 and m else None


def sha256(path: str) -> str | None:
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def _hermes() -> str:
    return str(Path(os.environ.get("LOCALAPPDATA", "")) / "hermes" / "hermes-agent" / "venv" / "Scripts" / "hermes.exe")


def apply_card(action: str, card: str, text: str) -> bool:
    args = {"comment": ["comment", card, text], "block": ["block", card, text], "complete": ["complete", card]}[action]
    try:
        return subprocess.run([_hermes(), "kanban", *args], capture_output=True, timeout=90).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _load(path: Path, default: dict | None = None) -> dict:
    if default is not None and not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _save(path: Path, doc: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def run_once(config_path: Path = CONFIG, now: dt.datetime | None = None) -> str:
    config = _load(config_path)
    state_path = config_path.with_name("state.json")
    state = _load(state_path, default={})
    now = now or dt.datetime.now().astimezone()
    statuses = {r["kernel"]: kaggle_status(config["kaggle"], r["kernel"]) for r in active_runs(config, state)}
    hashes = {x["path"]: sha256(x["path"]) for x in config.get("rules", [])}
    lines, state = evaluate(config, statuses, hashes, state, now)
    failed = [text for action, card, text in card_updates(config, state) if not apply_card(action, card, text)]
    if failed:
        lines.append(f"[주의] 칸반 카드를 고치지 못했습니다: {failed[0]}")
    _save(state_path, state)
    return "\n".join(lines)


def add_run(kernel: str, label: str, group: str, config_path: Path = CONFIG) -> None:
    config = _load(config_path)
    if group not in {g["key"] for g in config.get("groups", [])}:
        raise SystemExit(f"없는 묶음: {group}")
    config["runs"].append({"kernel": kernel, "label": label, "group": group,
                           "started": dt.datetime.now().astimezone().isoformat(timespec="seconds")})
    _save(config_path, config)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["add"] and len(sys.argv) == 5:
        add_run(*sys.argv[2:5])
        print("추가함")
    else:
        out = run_once()
        if out:
            print(out)
