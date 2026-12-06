"""총괄용 티켓 만들기 도우미 (8-5). 정해진 종류의 하위 티켓을 만들고, 이 요청 티켓이 그 티켓을 기다리게 한다.

  python3 out/pc_ticket.py propose --dataset can_mh
  python3 out/pc_ticket.py select --analysis-run R-...-analyze-xxxx --count 135
  python3 out/pc_ticket.py kit --select-run R-...-select-xxxx --analysis-run R-...-analyze-xxxx
  python3 out/pc_ticket.py finish        (승인된 키트 보고를 이 요청 티켓에 글자 그대로 복사하고 제출)
요청 티켓 하나 = 대화 하나다. 하위 티켓의 도구 호출은 모두 session_id=PC-<요청 티켓 번호>를 쓴다.
하위 티켓이 끝나면 Paperclip이 이 요청 티켓의 담당(총괄)을 다시 깨운다.
"""
import argparse
import json
import os
import urllib.request

BASE = os.environ.get("PAPERCLIP_API_URL", "http://127.0.0.1:3100").rstrip("/")
BASE = BASE if BASE.endswith("/api") else BASE + "/api"
COMPANY = "a33e9891-7fea-474d-b790-36ace15e6803"
ANALYST = "4f6a31b0-1b0b-4f39-9d95-4bd769391f82"
REVIEWER = "eb8eba89-5046-435c-a4c6-1ce7cb060939"
TOKEN, RUN, TASK = os.environ.get("PAPERCLIP_API_KEY"), os.environ.get("PAPERCLIP_RUN_ID"), os.environ.get("PAPERCLIP_TASK_ID")


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json; charset=utf-8", "Authorization": "Bearer " + TOKEN, "X-Paperclip-Run-Id": RUN})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def stages(review, approval):
    s = []
    if review:
        s.append({"type": "review", "participants": [{"type": "agent", "agentId": REVIEWER}], "approvalsNeeded": 1})
    if approval:
        s.append({"type": "approval", "participants": [{"type": "user", "userId": "local-board"}], "approvalsNeeded": 1})
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["propose", "select", "kit", "finish"])
    ap.add_argument("--dataset", default="can_mh")
    ap.add_argument("--analysis-run"); ap.add_argument("--count", type=int); ap.add_argument("--select-run")
    a = ap.parse_args()
    if not (TOKEN and RUN and TASK):
        raise SystemExit("Paperclip 실행 환경이 아니다")
    parent = call("GET", f"/issues/{TASK}")
    sid = "PC-" + parent["identifier"]
    if a.kind == "finish":
        # 승인된 최종 보고를 모델이 다시 쓰면 글이 바뀐다(8-5 재시험: 여섯 가지 -> 열두 가지). 코드가 글자 그대로 복사한다.
        kids = [i for i in call("GET", f"/companies/{COMPANY}/issues") if i.get("parentId") == TASK and i["title"].endswith("키트와 최종 보고") and i["status"] == "done"]
        if not kids:
            raise SystemExit("승인이 끝난 키트 티켓이 없다. 사유를 요청 티켓에 적고 멈춘다")
        kid = sorted(kids, key=lambda i: int(i["identifier"].split("-")[1]))[-1]
        reports = [c for c in call("GET", f"/issues/{kid['id']}/comments") if c.get("authorAgentId") == ANALYST]
        if not reports:
            raise SystemExit("키트 티켓에 분석가 보고가 없다")
        body = sorted(reports, key=lambda c: c["createdAt"])[-1]["body"]
        head = f"최종 보고 ({kid['identifier']} 승인본, 글자 그대로 복사)"
        call("PATCH", f"/issues/{TASK}", {"status": "done", "comment": head + chr(10) * 2 + body})
        print("OK finish", kid["identifier"], "->", parent["identifier"])
        return
    common = f"이 요청의 모든 도구 호출은 session_id=\"{sid}\"를 씁니다 (이 티켓의 번호가 아니라 요청 티켓의 번호입니다). 한국어로만 씁니다. 마지막 행동은 반드시 제출(pc_submit.py done)입니다."
    if a.kind == "propose":
        title, review, approval = f"선별안 제안 ({a.dataset})", True, True
        desc = (f"{a.dataset} 데이터로 선별안을 제안하세요. 1) check_input(dataset={a.dataset}) 지원하지 않으면 사유만 쓰고 멈춤 2) analyze_data(dataset={a.dataset})로 run_id(R-...) 받기 "
                f"3) recommend_budget(dataset={a.dataset}) 4) 선별안 2~3개를 한 댓글로: run_id와 각 안의 \"개수 N개\", 추천 문구. 안의 개수는 recommend_budget 권고 개수와 전체 후보 수 중에서만 고르고 직접 정한 개수나 평균 같은 통계는 쓰지 않는다. 제출 전에 댓글을 verify_report로 대조한다. 숫자는 도구 결과만 5) 제출(시스템이 검수 1과 사람 확인 1로 넘김). select_demos는 부르지 않습니다. " + common)
    elif a.kind == "select":
        if not (a.analysis_run and a.count):
            raise SystemExit("select는 --analysis-run과 --count가 필요하다")
        title, review, approval = f"선별 실행 ({a.count}개)", True, False
        desc = (f"사람이 확정한 {a.count}개로 선별합니다. select_demos(analysis_run_id=\"{a.analysis_run}\", budget={a.count}, session_id=\"{sid}\"). 개수는 반드시 {a.count}. "
                f"거부되면 우회하지 말고 사유를 쓰고 멈춤. 선별 run_id, 고른 시범 수, 선별 규칙을 도구 결과 그대로 댓글에 쓰고 제출(검수 2로 넘어감). build_kit은 부르지 않습니다. " + common)
    else:
        if not (a.select_run and a.analysis_run):
            raise SystemExit("kit는 --select-run과 --analysis-run이 필요하다")
        title, review, approval = "키트와 최종 보고", True, True
        desc = (f"검수를 통과한 선별({a.select_run})로 키트를 만들고 최종 보고를 씁니다. build_kit(session_id=\"{sid}\"). 거부되면 우회하지 말고 멈춤. "
                f"이 요청의 분석 run은 {a.analysis_run} 하나뿐이다. check_input, analyze_data, recommend_budget, select_demos는 부르지 않는다(새 분석은 근거가 아니고 시스템이 거부한다). 근거표 추천 문구의 근거 run은 {a.analysis_run}로 쓴다. "
                "보고: 선별 run_id, 고른 시범 수, 키트 시범 수, 키트 지문, 근거표 추천 문구. 숫자는 도구 결과 그대로. 학습은 하지 않았고 사용자가 키트로 직접 한다는 한 줄 포함. 제출(검수 2와 사람 확인 2로 넘어감). " + common)
    body = {"title": f"[{parent['identifier']}] {title}", "description": desc, "status": "todo", "assigneeAgentId": ANALYST, "parentId": TASK,
            "executionPolicy": {"mode": "normal", "stages": stages(review, approval), "commentRequired": True, "maxReviewRounds": 2}}
    child = call("POST", f"/companies/{COMPANY}/issues", body)
    child = child.get("issue", child)
    call("PATCH", f"/issues/{TASK}", {"status": "blocked", "blockedByIssueIds": [child["id"]],
                                      "comment": f"{child['identifier']}({title})를 분석가에게 맡기고 기다립니다. 대화 ID: {sid}"})
    print("OK", child["identifier"], "session", sid)


main()
