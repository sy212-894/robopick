"""Paperclip 직원 4명을 만들거나 고친다 (8-3). 여러 번 돌려도 같은 결과.

  python paperclip/setup_employees.py            계획만 보기
  python paperclip/setup_employees.py --apply    적용
각 직원은 Hermes 프로필(자기 모델, 자기 도구 입구)을 따로 쓴다. 지시 파일은 paperclip/instructions/.
키는 출력하지 않는다. 프로필에는 모델 키 한 줄만 복사한다.
"""
from __future__ import annotations

import argparse
import json
import re
import os
import subprocess
import urllib.request
from pathlib import Path

from curation_tools import employees as EMP

ROOT = Path(__file__).resolve().parent
BASE = "http://127.0.0.1:3100/api"
COMPANY = "a33e9891-7fea-474d-b790-36ace15e6803"
HERMES = Path(os.environ["LOCALAPPDATA"]) / "hermes"
PROFILES = HERMES / "profiles"
CWD = "C:\\paperclip\\work\\robopick"
# 모델: 검수자는 만든 쪽(분석가, 총괄)과 달라야 한다 (요구사항 E1)
EMPLOYEES = {
    "orchestrator": {"name": "Orchestrator", "role": "ceo", "title": "총괄 - 배정과 되돌림 판단", "icon": "crown",
                     "model": "qwen/qwen3.6-35b-a3b", "toolsets": "terminal,file",
                     "capabilities": "요청을 티켓으로 나누고 직원에게 배정한다. 계산 도구가 없다."},
    "researcher": {"name": "Researcher", "role": "researcher", "title": "리서처 - 근거 수집", "icon": "search",
                   "model": "google/gemma-4-26b-a4b-it", "toolsets": "terminal,file",
                   "capabilities": "근거표와 출처를 읽어 모은다. 해석과 판정은 하지 않는다."},
    "analyst": {"name": "Analyst", "role": "general", "title": "분석가 - 분석과 선별", "icon": "brain",
                "model": "qwen/qwen3.6-35b-a3b", "toolsets": "terminal,file",
                "capabilities": "접수 점검, 분석, 선별안 제안, 확정 뒤 선별과 키트."},
    "reviewer": {"name": "Reviewer", "role": "qa", "title": "검수자 - 숫자와 근거 대조", "icon": "shield",
                 "model": "z-ai/glm-5.3", "toolsets": "terminal,file",
                 "capabilities": "검수 1, 2. 숫자와 근거를 대조해 pass 또는 revise. 직접 고치지 않는다."},
}
AGENT_IDS = {"orchestrator": "38b67211-8195-4ad4-9685-f7d9c0652829", "researcher": "d2a82235-2292-46f8-9865-3cd35718da05", "analyst": "4f6a31b0-1b0b-4f39-9d95-4bd769391f82",
             "reviewer": "eb8eba89-5046-435c-a4c6-1ce7cb060939"}


def api(method: str, path: str, body=None):
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def profile_yaml(role: str, cfg: dict) -> str:
    spec = EMPLOYEES[role]
    out = f"model:\n  default: {spec['model']}\n  provider: openrouter\n  base_url: https://openrouter.ai/api/v1\n  api_mode: chat_completions\n"
    tools = EMP.tools_of(role, cfg)
    if tools:
        port = cfg["roles"][role]["port"]
        inc = "".join(f"        - {t}\n" for t in tools)
        out += f"mcp_servers:\n  curation:\n    url: http://127.0.0.1:{port}/mcp\n    connect_timeout: 30\n    enabled: true\n    tools:\n      include:\n{inc}"
    return out


def make_profile(role: str, cfg: dict) -> Path:
    d = PROFILES / f"rp-{role}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.yaml").write_text(profile_yaml(role, cfg), encoding="utf-8")
    key = [l for l in (HERMES / ".env").read_text(encoding="utf-8").splitlines() if l.startswith("OPENROUTER_API_KEY=")]
    if not key:
        raise SystemExit("OPENROUTER_API_KEY를 기본 Hermes 설정에서 찾지 못했다")
    (d / ".env").write_text(key[0] + "\n", encoding="utf-8")
    return d


# 총괄(CEO 역할)에는 Paperclip이 스킬을 하나 더 붙인다. 오류 메시지가 알려 준 대상 경로 (버전 폴더가 바뀌면 다시 확인)
PAPERCLIP_SKILLS = "C:/paperclip/home/instances/default/skills/a33e9891-7fea-474d-b790-36ace15e6803/__versions__"
EXTRA_SKILLS = {"orchestrator": {"paperclip-board": "C:/paperclip/home/instances/default/skills/a33e9891-7fea-474d-b790-36ace15e6803/__versions__/8b22e41f-1801-4440-b6f1-adec5a61f18c/4304d1e3-d0bb-4a0d-848b-d43b1212f54e"}}


def link_skills(home: Path, role: str = "") -> list[str]:
    """Paperclip은 직원 폴더에 스킬 바로가기를 만드는데, Windows에서 심볼릭 링크는 권한 오류(EPERM)가 난다.
    12주차 기본 폴더(~/.hermes/skills)가 쓰는 정션(권한 불필요)을 같은 대상으로 미리 만들어 두면 Paperclip이 건너뛴다."""
    src = Path.home() / ".hermes" / "skills"
    out = []
    (home / "skills").mkdir(exist_ok=True)
    for link in src.iterdir():
        if not link.is_junction() if hasattr(link, "is_junction") else False:
            continue
        dst = home / "skills" / link.name
        if os.path.lexists(dst):
            continue
        target = os.readlink(link)
        target = target[4:] if target.startswith(chr(92) * 2 + "?" + chr(92)) else target
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"New-Item -ItemType Junction -Path '{dst}' -Target '{target}' | Out-Null"], check=True)
        out.append(link.name)
    # Paperclip이 회사 스킬(기본 4개 이상)을 모든 직원에게 동기화하므로 전부 미리 정션으로 만든다
    base = Path(PAPERCLIP_SKILLS)
    extra = dict(EXTRA_SKILLS.get(role, {}))
    for skill_md in sorted(base.glob("*/*/SKILL.md")):
        m = re.search(r"^name:\s*(\S+)", skill_md.read_text(encoding="utf-8"), re.M)
        if m:
            extra.setdefault(m.group(1), skill_md.parent.as_posix())
    for name, target in extra.items():
        dst = home / "skills" / name
        if not os.path.lexists(dst):
            subprocess.run(["powershell", "-NoProfile", "-Command",
                            f"New-Item -ItemType Junction -Path '{dst}' -Target '{target}' | Out-Null"], check=True)
            out.append(name)
    return out


INSTRUCTION_ROOT = Path("C:/paperclip/setup/employees")


def write_instructions(role: str) -> Path:
    """직원마다 지시 파일을 따로 둔다. 한 파일을 같이 쓰면 마지막에 쓴 직원의 지시가 모두에게 적용된다 (2026-12-06 발견)."""
    d = INSTRUCTION_ROOT / role
    d.mkdir(parents=True, exist_ok=True)
    (d / "AGENTS.md").write_text((ROOT / "instructions" / f"{role}.md").read_text(encoding="utf-8"), encoding="utf-8")
    return d


def adapter_config(role: str, home: Path) -> dict:
    spec = EMPLOYEES[role]
    d = write_instructions(role)
    return {"instructionsFilePath": str(d / "AGENTS.md"), "instructionsRootPath": str(d), "instructionsEntryFile": "AGENTS.md",
            "instructionsBundleMode": "external","hermesCommand": str(HERMES / "bin" / "hermes.exe"), "cwd": CWD, "timeoutSec": 600, "maxTurns": 20, "maxTurnsPerRun": 20,
            "toolsets": spec["toolsets"] + (",curation" if EMP.tools_of(role) else ""), "model": spec["model"], "provider": "openrouter", "env": {"HERMES_HOME": str(home)}}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    cfg = EMP.load()
    for role, spec in EMPLOYEES.items():
        print(f"{role:13} 모델 {spec['model']:32} 도구 {EMP.tools_of(role, cfg) or '없음'} 입구 {cfg['roles'][role]['port']}")
    if len({EMPLOYEES['reviewer']['model']} & {EMPLOYEES['analyst']['model'], EMPLOYEES['orchestrator']['model']}):
        raise SystemExit("검수자 모델이 만든 쪽과 같다")
    if not a.apply:
        return
    for role, spec in EMPLOYEES.items():
        home = make_profile(role, cfg)
        print("스킬 정션", role, link_skills(home, role))
        md = (ROOT / "instructions" / f"{role}.md").read_text(encoding="utf-8")
        body = {"name": spec["name"], "role": spec["role"], "title": spec["title"], "icon": spec["icon"], "reportsTo": None,
                "capabilities": spec["capabilities"], "adapterType": "hermes_local", "adapterConfig": adapter_config(role, home),
                "runtimeConfig": {"heartbeat": {"enabled": False, "wakeOnDemand": True}}, "budgetMonthlyCents": 100}
        if role in AGENT_IDS:
            aid = AGENT_IDS[role]
            api("PATCH", f"/agents/{aid}", body)
        else:
            r = api("POST", f"/companies/{COMPANY}/agents", {**body, "instructionsBundle": {"entryFile": "AGENTS.md", "files": {"AGENTS.md": md}}})
            aid = (r.get("agent") or r)["id"]
            AGENT_IDS[role] = aid
        api("PATCH", f"/agents/{aid}", {"adapterConfig": adapter_config(role, home)})
        print("적용", role, aid)
    import shutil
    for f in ("paperclip_api_utf8.py", "pc_submit.py", "pc_ticket.py"):
        shutil.copy(ROOT / "tools" / f, Path(CWD) / "out" / f)
    (ROOT / "agent_ids.json").write_text(json.dumps(AGENT_IDS, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
