"""검수와 사람 승인 단계가 붙은 티켓을 만든다 (8-4).
  python -m paperclip.make_ticket --agent analyst --title "..." --desc-file 설명.md [--no-approval]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from paperclip.setup_employees import AGENT_IDS, COMPANY, api


def create(agent: str, title: str, desc: str, review: bool = True, approval: bool = True, rounds: int = 2) -> dict:
    stages = []
    if review:
        stages.append({"type": "review", "participants": [{"type": "agent", "agentId": AGENT_IDS["reviewer"]}], "approvalsNeeded": 1})
    if approval:
        stages.append({"type": "approval", "participants": [{"type": "user", "userId": "local-board"}], "approvalsNeeded": 1})
    body = {"title": title, "description": desc, "status": "todo", "assigneeAgentId": AGENT_IDS[agent]}
    if stages:
        body["executionPolicy"] = {"mode": "normal", "stages": stages, "commentRequired": True, "maxReviewRounds": rounds}
    r = api("POST", f"/companies/{COMPANY}/issues", body)
    return r.get("issue", r)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--agent", required=True); p.add_argument("--title", required=True); p.add_argument("--desc-file", required=True)
    p.add_argument("--no-review", action="store_true"); p.add_argument("--no-approval", action="store_true")
    a = p.parse_args()
    i = create(a.agent, a.title, Path(a.desc_file).read_text(encoding="utf-8"), not a.no_review, not a.no_approval)
    print(i["identifier"], i["id"], i["status"])
