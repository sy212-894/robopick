"""curation-tools MCP 서버: check_input, suggest_datasets, analyze_data, recommend_budget, research_evidence, pending_analysis, select_demos, review_selection, build_kit,
judge_results, train_evaluate, verify_report, log_event를 Dify 같은 MCP 클라이언트에 도구로 제공한다.

- 주소: http://127.0.0.1:8800/mcp (Dify 컨테이너에서는 http://host.docker.internal:8800/mcp)
- 도구 인자는 LLM이 정하므로 파일 경로를 직접 받지 않는다. 데이터는 이름(DATASETS, 목록에 있고 내려받은 파일)으로 고르거나
  사용자가 올린 파일은 UPLOAD_ROOT 안의 파일 이름으로만 고른다.
  run_id는 형식을 검사한 뒤 RUNS_ROOT 바로 아래 폴더만 읽는다.
- LLM에는 요약본만 돌려준다 (시범 ID 목록, 숙련도 라벨 제외).
- 모든 도구 호출은 자동으로 EVENTS_PATH에 기록된다 (시작, 끝, 걸린 시간, 인자, 성공 여부).

실행: python -m curation_tools.server
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from curation_tools import analyze as A
from curation_tools import employees as EMP
from curation_tools import check_report as C
from curation_tools import evidence as E
from curation_tools import history as HS
from curation_tools import intake as I
from curation_tools import judge as J
from curation_tools import kit as K
from curation_tools import plans as P
from curation_tools import ragas_cost as RC
from curation_tools import research as RS
from curation_tools import review as R
from curation_tools import select_demos as S
from curation_tools import suggest as SG
from curation_tools import train_eval as T

HOST, PORT = "127.0.0.1", 8800
RAW_ROOT = Path("C:/curation-data/raw")
UPLOAD_ROOT = Path("C:/curation-data/uploads")  # 웹에서 올린 사용자 파일
UPLOAD_NAME_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z_.-]{0,100}\.hdf5$")
RESULT_UPLOAD_ROOT = UPLOAD_ROOT / "results"  # 사용자가 올린 학습 결과 파일
RESULT_NAME_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z_.-]{0,120}\.json$")
DATASETS = {"can_mh": RAW_ROOT / "can_mh_low_dim.hdf5", "square_mh": RAW_ROOT / "square_mh_low_dim.hdf5"}
RUNS_ROOT = A.DEFAULT_OUT_ROOT
EVENTS_PATH = Path("C:/curation-data/logs/events.jsonl")
RUN_ID_RE = re.compile(r"^R-[0-9A-Za-z_-]{1,60}$")
SESSION_ID_RE = re.compile(r"^[0-9A-Za-z_-]{1,80}$")
MAX_DETAIL = 2000
REPO = Path(__file__).resolve().parent.parent
RAGAS_PY = Path("C:/miniconda3/envs/ragas-eval/python.exe")
RUN_NAME_RE = re.compile(r"^[0-9A-Za-z_-]{1,40}$")
# 사람이 개수를 확정하면 Dify의 기록 노드가 log_event(stage="approval", event="approved")에 이 말을 남긴다
CONFIRM_RE = re.compile(r"개수 확정\s*(\d+)\s*개")
WEIGHTS_RE = re.compile(r"가중치\s*\[([^\]]*)\]")  # 같은 기록에 남긴 확정 가중치. 없으면 기본값

# DNS 리바인딩 방어는 켜 두고, Dify 컨테이너가 쓰는 host.docker.internal만 허용 목록에 추가 (0단계에서 확인)
security = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=["127.0.0.1:*", "localhost:*", "host.docker.internal:*"],
    allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://host.docker.internal:*"],
)
mcp = FastMCP("curation-tools", host=HOST, port=PORT, transport_security=security)


def _datasets() -> dict[str, Path]:
    """분석할 수 있는 데이터: 기본 2개 + 목록(catalog)에 있고 내려받아 둔 파일."""
    out = dict(DATASETS)
    for d in SG.load_catalog()["datasets"]:
        f = RAW_ROOT / f"{d['id']}_low_dim.hdf5"
        if d["support"] != "unsupported" and f.exists():
            out.setdefault(d["id"], f)
    return out


def _upload_path(file_name: str) -> Path:
    if not UPLOAD_NAME_RE.match(file_name):
        raise ValueError("file_name은 올린 파일의 이름(영문·숫자·_.-, .hdf5)만 받는다")
    path = (UPLOAD_ROOT / file_name).resolve()
    if path.parent != UPLOAD_ROOT.resolve() or not path.is_file():
        raise ValueError(f"올린 파일을 찾을 수 없음: {file_name}")
    return path


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="milliseconds")


def _new_run_id(kind: str) -> str:
    return f"R-{dt.datetime.now():%Y%m%d-%H%M%S}-{kind}-{uuid.uuid4().hex[:4]}"


def _check_session(session_id: str | None) -> str | None:
    if session_id is not None and not SESSION_ID_RE.match(session_id):
        raise ValueError("session_id는 영문, 숫자, -, _ 80자 이내만 허용한다")
    return session_id


def _run_dir(run_id: str) -> Path:
    """run_id 형식을 검사하고 RUNS_ROOT 바로 아래 폴더만 돌려준다 (다른 경로 접근 차단)."""
    if not RUN_ID_RE.match(run_id):
        raise ValueError(f"잘못된 run_id 형식: {run_id!r}")
    path = (RUNS_ROOT / run_id).resolve()
    if path.parent != RUNS_ROOT.resolve() or not path.is_dir():
        raise ValueError(f"run_id를 찾을 수 없음: {run_id}")
    return path


def write_event(record: dict) -> None:
    EVENTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(EVENTS_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": _now(), **record}, ensure_ascii=False) + "\n")


def _traced(tool: str, args: dict, session_id: str | None, fn: Callable[[], dict]) -> dict:
    """도구 실행 앞뒤로 기록을 남긴다. Dify가 log_event를 부르지 않아도 호출 이력이 남는다."""
    call_id = uuid.uuid4().hex[:8]
    base = {"session_id": session_id, "call_id": call_id, "tool": tool}
    write_event({**base, "event": "tool_start", "args": args})
    t0 = time.perf_counter()
    try:
        result = fn()
    except Exception as e:
        write_event({**base, "event": "tool_error", "error": f"{type(e).__name__}: {e}",
                     "duration_sec": round(time.perf_counter() - t0, 3)})
        raise
    write_event({**base, "event": "tool_end", "run_id": result.get("run_id"),
                 "duration_sec": round(time.perf_counter() - t0, 3)})
    return result


def _data_path(dataset: str, file_name: str | None) -> Path:
    if file_name:
        return _upload_path(file_name)
    known = _datasets()
    if dataset not in known:
        raise ValueError(f"알 수 없는 dataset: {dataset!r}. 사용 가능: {sorted(known)}")
    return known[dataset]


def _upload_name(path: Path) -> str | None:
    """올린 파일의 이름이 우리가 실험한 데이터와 같아도 내용이 다르면 그 근거를 빌려 쓰지 못하게 다른 이름을 준다."""
    name = A.dataset_name(path)
    reserved = {r["dataset"] for r in E.load()["rows"]} | set(DATASETS) | {d["id"] for d in SG.load_catalog()["datasets"]}
    if name not in reserved:
        return None
    original = _datasets().get(name)
    if original and original.exists() and A._sha256(original) == A._sha256(path):
        return None
    return f"my_{name}"


def _intake(path: Path, session_id: str | None) -> dict:
    """접수 점검을 하고 결과를 기록한다."""
    report = I.check(path)
    write_event({"session_id": session_id, "tool": "check_input", "event": "intake", "supported": report["supported"],
                 "file": path.name, "codes": [p["code"] for p in report["problems"]], "message_md": report["message_md"]})
    return report


@mcp.tool()
def check_input(dataset: str = "can_mh", file_name: str | None = None, session_id: str | None = None) -> dict[str, Any]:
    """데이터가 지원 범위인지 분석 전에 점검한다 (로봇 종류, 형식, 필수 항목, 행동 구성, 작업).

    dataset: 데이터셋 이름 (analyze_data와 같다). file_name: 올린 파일 이름 (선택, 주면 dataset 대신).
    반환: supported(true/false), problems(걸린 것마다 이유와 대안), warnings, info, message_md(사용자에게 그대로 보여줄 안내).
    """
    _check_session(session_id)
    path = _data_path(dataset, file_name)
    return _traced("check_input", {"dataset": dataset, "file_name": file_name}, session_id, lambda: _intake(path, session_id))


@mcp.tool()
def analyze_data(dataset: str = "can_mh", grid: int = 3, file_name: str | None = None,
                 session_id: str | None = None) -> dict[str, Any]:
    """시범 데이터셋을 분석하고 선별 전 진단을 한다. 선별(select_demos)은 사람이 진단을 보고 개수를 정한 뒤에 한다.

    dataset: 데이터셋 이름. "can_mh"(robomimic Can: 캔 옮기기, Multi-Human 300개) 또는
             "square_mh"(robomimic Square: 너트를 기둥에 끼우기, Multi-Human 300개, 더 어려움).
             suggest_datasets 목록에 있고 내려받아 둔 데이터 이름도 받는다.
    grid: 조건 격자 크기 (2~5, 기본 3).
    file_name: 사용자가 웹에서 올린 robomimic hdf5 파일 이름 (선택). 주면 dataset 대신 이 파일을 분석한다.
    session_id: 같은 대화의 호출을 묶는 ID (선택). Dify에서는 대화 ID를 넣는다.
    반환: run_id, 조건별 통계, 진단(diagnosis: 위치 편중과 부족한 칸, 수집 계획, 거의 같은 시범 쌍), 추천 개수(recommend).
    시범 목록과 숙련도 라벨은 포함하지 않는다.
    먼저 접수 점검(check_input)을 한다. 지원하지 않는 데이터면 분석하지 않고 status "unsupported"와 안내(message_md)를 돌려준다.
    """
    _check_session(session_id)
    path = _data_path(dataset, file_name)
    if not 2 <= grid <= 5:
        raise ValueError("grid는 2~5 사이여야 한다")

    def work() -> dict:
        report = _intake(path, session_id)
        if not report["supported"]:
            return {"status": "unsupported", "run_id": None, "problems": report["problems"], "message_md": report["message_md"]}
        out = A.run(path, out_root=RUNS_ROOT, grid=grid, run_id=_new_run_id("analyze"),
                    label=_upload_name(path) if file_name else None)
        summary = json.loads((out / "analysis_summary.json").read_text(encoding="utf-8"))
        summary["recommend"] = _recommendation(summary["dataset"]["name"], summary["dataset"].get("n_candidates"))
        if report["warnings"]:
            summary["intake_warnings"] = report["warnings"]
        return summary

    return _traced("analyze_data", {"dataset": dataset, "grid": grid, "file_name": file_name}, session_id, work)


@mcp.tool()
def suggest_datasets(goal: str, session_id: str | None = None) -> dict[str, Any]:
    """학습 목적 문장으로 robomimic 데이터셋 후보를 고른다 (사용자에게 데이터가 없을 때).

    goal: 사용자가 말한 학습 목적 (예: "캔을 집어 통에 옮기기를 학습시키고 싶어").
    반환: 후보(작업, 데이터 종류, 시범 수, 이 에이전트에서 가능한 일 support/verify, 고른 이유)와 출처 URL.
    맞는 작업이 없으면 status no_match와 고를 수 있는 작업 목록을 돌려준다. 후보를 지어내지 않는다.
    """
    _check_session(session_id)
    if not goal or len(goal) > 500:
        raise ValueError("goal은 1~500자")
    return _traced("suggest_datasets", {"goal": goal}, session_id, lambda: SG.suggest(goal))


@mcp.tool()
def recommend_budget(dataset: str, budget: int | None = None, session_id: str | None = None) -> dict[str, Any]:
    """학습 실험 근거표에서 몇 개를 고르면 되는지 추천하고, 요청한 개수의 근거를 찾는다.

    dataset: 데이터셋 이름 (예: "can_mh").
    budget: 사용자가 말한 개수 (선택). 주면 그 개수가 실험으로 확인됐는지, 아니면 가장 가까운 실험 결과를 돌려준다.
    반환: recommend(추천 개수와 이유), rule(추천 규칙), lookup(status tested/not_tested/no_evidence와 근거 행).
    """
    _check_session(session_id)

    def work() -> dict:
        doc = E.load()
        out = {"rule": doc["rule"], "recommend": E.recommend(dataset, doc)}
        if budget:
            out["lookup"] = E.lookup(dataset, budget, doc)
        return out

    return _traced("recommend_budget", {"dataset": dataset, "budget": budget}, session_id, work)


@mcp.tool()
def research_evidence(dataset: str, session_id: str | None = None) -> dict[str, Any]:
    """데이터셋의 근거를 모은 JSON: 근거표의 수치와 추천, gbrain의 출처(실험 페이지, 이력의 날짜와 파일).

    dataset: can_mh, square_mh, lift_mh, transport_mh, libero_drawer, lerobot_samples 중 하나.
    반환: evidence(status, recommend, rows), sources(status 직접 읽음/사본/출처 점검 불가), gaps(빈 곳과 이유).
    수치는 근거표의 것만 담는다.
    """
    _check_session(session_id)
    return _traced("research_evidence", {"dataset": dataset}, session_id, lambda: RS.research(dataset))


@mcp.tool()
def past_experiments(query: str, session_id: str | None = None) -> dict[str, Any]:
    """"지난 실험 뭐 했어?" 같은 질문의 답(md). query: 사용자가 쓴 문장 그대로 (데이터 이름을 여기서 찾는다).

    근거표의 개수별 성공률과 추천 개수, gbrain 사본의 실험 날짜를 담는다. 학습 결과가 없는 점검 작업은 담지 않는다.
    """
    _check_session(session_id)
    return _traced("past_experiments", {"query": query}, session_id, lambda: {"md": HS.answer_md(query)})


def _recommendation(name: str, n_candidates: int | None) -> dict:
    """추천 개수와 이유. 추천이 없고 후보가 기본값보다 적으면 기본값을 후보 수로 적는다."""
    rec = E.recommend(name)
    reason = rec["reason"]
    if not rec["budget"] and n_candidates and n_candidates < E.DEFAULT_BUDGET:
        reason = reason.replace(f"기본값 {E.DEFAULT_BUDGET}개를 쓰며", f"기본값은 선별 후보 수인 {n_candidates}개이며")
    return {"budget": rec["budget"], "basis": rec["basis"], "reason": reason}


def _ts(e: dict) -> float:
    return dt.datetime.fromisoformat(e["ts"]).timestamp()


@mcp.tool()
def pending_analysis(budget: int = 0, since_ts: float = 0, session_id: str | None = None) -> dict[str, Any]:
    """이 대화에서 이번 차례(since_ts 이후)에 만든 분석 중 아직 선별하지 않은 것과, 사람이 개수를 정할 때 볼 정보를 돌려준다.

    budget: 사용자가 요청 문장에서 말한 개수 (0이면 말하지 않음).
    since_ts: 이번 차례가 시작된 시각 (유닉스 초). 이전 차례의 분석으로 개수 확인을 다시 묻지 않게 한다.
    반환: status "pending"(진단, 추천 개수와 이유, 기본 개수, 기본 개수의 근거, 규칙 점검, 접수 점검의 주의),
    "unsupported"(접수 점검에서 막힘, 안내 message_md) 또는 "none".
    """
    _check_session(session_id)

    def work() -> dict:
        last, picked, blocked, warnings = None, False, None, []
        if session_id and EVENTS_PATH.exists():
            for line in EVENTS_PATH.read_text(encoding="utf-8").splitlines():
                e = json.loads(line)
                if e.get("session_id") != session_id:
                    continue
                if e.get("event") == "intake" and _ts(e) >= since_ts - 5:
                    blocked = None if e["supported"] else e
                    warnings = e["message_md"].split("\n")[1:] if e["supported"] else []
                if e.get("event") != "tool_end":
                    continue
                if e.get("tool") == "analyze_data" and e.get("run_id") and _ts(e) >= since_ts - 5:
                    last, picked, blocked = e["run_id"], False, None
                elif e.get("tool") == "select_demos" and last:
                    picked = True
        if blocked:  # 이번 차례의 마지막 점검에서 막혔으면 그 안내를 그대로 보여 준다
            return {"status": "unsupported", "message_md": blocked["message_md"], "codes": blocked["codes"]}
        if not last or picked:
            return {"status": "none"}
        summary = json.loads((_run_dir(last) / "analysis_summary.json").read_text(encoding="utf-8"))
        name = summary["dataset"]["name"]
        n_cand = summary["dataset"].get("n_candidates") or 270
        rec = _recommendation(name, n_cand)
        default, note = P.default_budget(name, n_cand, budget)
        opts = P.options(name, n_cand)
        write_event({"session_id": session_id, "tool": "pending_analysis", "event": "plans_shown", "run_id": last,
                     "budgets": [o["budget"] for o in opts], "default": default})
        return {"status": "pending", "run_id": last, "dataset": name, "n_candidates": n_cand,
                "split_note": summary["dataset"].get("split_note"), "diagnosis": summary.get("diagnosis"),
                "recommend": rec, "requested": budget or None,
                "default_budget": default, "default_note": note, "lookup": E.lookup(name, default), "plans": opts,
                "plans_md": P.options_md(opts), "methods_md": P.methods_md(name, default),
                "rule_check": summary.get("rule_check"), "intake_warnings": warnings}

    return _traced("pending_analysis", {"budget": budget}, session_id, work)


@mcp.tool()
def verify_report(answer: str, session_id: str | None = None) -> str:
    """보고 문장의 숫자를 이 대화의 실행 기록·근거표와 대조해, 보고 아래에 붙일 결과 문장을 돌려준다.

    answer: 사용자에게 보낼 보고 전체 (20000자 이내).
    session_id: 대화 ID. 이 대화에서 만든 실행 기록만 원본으로 쓴다.
    """
    _check_session(session_id)
    if len(answer) > 20000:
        raise ValueError("answer는 20000자 이내")
    out = {}

    def work() -> dict:
        ids = C.run_ids(session_id, EVENTS_PATH) if session_id and EVENTS_PATH.exists() else []
        out.update(C.check(answer, ids, RUNS_ROOT))
        write_event({"session_id": session_id, "tool": "verify_report", "event": "number_check",
                     "numbers": out["numbers"], "checked": out["checked"], "unmatched": out["unmatched"]})
        return {}

    _traced("verify_report", {"chars": len(answer)}, session_id, work)
    return C.footer(out)


@mcp.tool()
def select_demos(analysis_run_id: str | None = None, budget: int = 0, seed: int = 0,
                 session_id: str | None = None, weights: str = "") -> dict[str, Any]:
    """analyze_data 결과를 바탕으로 학습에 쓸 시범을 예산만큼 고르고, 비교용 무작위 기준선을 함께 만든다.
    고른 결과는 필터 키를 넣은 hdf5 복사본으로 저장되어 사용자가 바로 학습에 쓸 수 있다.

    analysis_run_id: analyze_data가 돌려준 run_id (선택). 없으면 이 대화의 가장 최근 분석을 쓴다.
    budget: 고를 시범 수 (10~후보 수). 0이면 근거표의 추천 개수 (추천이 없으면 150).
    seed: 무작위 기준선의 난수 시작값.
    session_id: 같은 대화의 호출을 묶는 ID. 이 대화에서 사람이 이 분석의 개수를 확정한 기록이 있어야 실행된다.
    weights: 품질 신호 가중치 "길이,정지 비율,이동 거리,그리퍼 개폐" (각 0~3 정수, 비어 있으면 1,1,1,1). 사람이 확정한 값과 같아야 한다.
             기본값과 비율이 다르면 그 선별은 학습 실험 근거가 없다.
    반환: run_id, 조건별 배분(planned/selected/shortage), 묶음별 시범 수·총 프레임, 규칙 검사 결과(checks.verdict가 pass인지 확인),
    학습용 필터 키 이름. 시범 ID 목록과 숙련도 라벨은 포함하지 않는다.
    """
    _check_session(session_id)
    analysis_run_id = analysis_run_id or (session_id and _latest_tool_run(session_id, "analyze_data"))
    if not analysis_run_id:
        raise ValueError("분석 결과가 없다. 먼저 analyze_data")
    analysis_path = _run_dir(analysis_run_id) / "analysis.json"
    if not analysis_path.exists():
        raise ValueError(f"{analysis_run_id}는 analyze_data 결과가 아니다")
    summary = json.loads((analysis_path.parent / "analysis_summary.json").read_text(encoding="utf-8"))
    name = summary["dataset"]["name"]
    n_cand = summary["dataset"].get("n_candidates") or 270
    rec = E.recommend(name)
    # 개수 확인 카드는 추천 개수를 기본값으로 넣는다. 그대로 확정하면 요청이 아니라 추천으로 표기한다
    basis = "추천 (근거표)" if budget and budget == rec["budget"] else "요청"
    if not budget:
        budget, basis = (rec["budget"], "추천 (근거표)") if rec["budget"] else (min(S.DEFAULT_BUDGET, n_cand), "기본값 (근거 없음)")
    if not 10 <= budget <= n_cand:
        raise ValueError(f"고를 개수는 10~{n_cand} 사이여야 합니다 (입력 {budget}개, 선별 후보 {n_cand}개)")
    everything = budget == n_cand
    chosen = S.DEFAULT_WEIGHTS if everything else S.parse_weights(weights)  # 전부 쓰면 가중치는 결과에 영향이 없다
    _require_confirmation(session_id, analysis_run_id, budget, None if everything else chosen)
    custom = chosen != S.DEFAULT_WEIGHTS
    if everything:
        basis = "전체 (선별 안 함)"
    elif custom:
        basis = "가중치 변경 (근거 없음)"

    def work() -> dict:
        out = S.run(analysis_path, out_root=RUNS_ROOT, budget=budget, seed=seed, run_id=_new_run_id("select"), weights=chosen)
        res = json.loads((out / "selection_summary.json").read_text(encoding="utf-8"))
        res["budget_basis"] = basis
        res["all_selected"] = everything
        if everything or custom:
            res["evidence"] = {"status": "all" if everything else "custom_weights", "budget": budget, "rows": []}
        else:
            res["evidence"] = E.lookup(name, budget)
        return res

    args = {"analysis_run_id": analysis_run_id, "budget": budget, "seed": seed, "weights": list(chosen)}
    return _traced("select_demos", args, session_id, work)


def _events(session_id: str) -> list[dict]:
    if not EVENTS_PATH.exists():
        return []
    rows = (json.loads(line) for line in EVENTS_PATH.read_text(encoding="utf-8").splitlines())
    return [e for e in rows if e.get("session_id") == session_id]


def _confirmed_weights(detail: str) -> tuple[int, ...] | None:
    found = WEIGHTS_RE.search(detail)
    try:
        return S.parse_weights(found.group(1) if found else "")
    except ValueError:
        return None


def _human_marks(session_id: str | None, events: list[dict]) -> list[dict]:
    """사람 승인 기록. 직원(PC-티켓) 대화에서는 승인 다리(approval_bridge)가 쓴 기록만 인정한다.
    log_event로 쓴 글은 직원이 만들 수 있어 인정하지 않는다. Dify와 웹 대화는 지금처럼 log_event 기록을 쓴다."""
    marks = [e for e in events if e.get("event") == "agent_log" and e.get("stage") == "approval"]
    if EMP.is_employee_session(session_id):
        marks = [e for e in marks if e.get("tool") == "approval_bridge"]
    return marks


def _require_not_stopped(session_id: str | None, tool: str, run_id: str | None) -> None:
    """사용자가 중지한 뒤 새 확정이 없으면 선별과 키트를 시작하지 않는다. Dify의 중지가 실패해도 막는 두 번째 층."""
    stopped = False
    rows = _events(session_id) if session_id else []
    approvals = _human_marks(session_id, rows)
    for e in rows:
        if e.get("tool") == "web" and e.get("event") == "stopped":
            stopped = True
        elif e in approvals and e.get("agent_event") == "approved":
            stopped = False
    if not stopped:
        return
    why = "사용자가 실행을 중지했습니다"
    write_event({"session_id": session_id, "tool": tool, "event": "gate_refused", "run_id": run_id, "reason": why})
    raise ValueError(f"{why}. 다시 요청해 개수를 확정한 뒤에만 진행합니다")


def _require_confirmation(session_id: str | None, analysis_run_id: str, budget: int,
                          weights: tuple[int, ...] | None) -> None:
    """이 대화에서 사람이 이 분석에 대해 마지막으로 남긴 답이 "이 개수·가중치로 확정"일 때만 통과한다 (C5).
    weights가 None이면 가중치는 보지 않는다 (전부 쓰는 경우)."""
    _require_not_stopped(session_id, "select_demos", analysis_run_id)
    marks = [e for e in _human_marks(session_id, _events(session_id) if session_id else [])
             if e.get("run_id") == analysis_run_id]
    last = marks[-1] if marks else None
    found = CONFIRM_RE.search(last.get("detail", "")) if last and last.get("agent_event") == "approved" else None
    agreed = _confirmed_weights(last.get("detail", "")) if found else None
    if found and int(found.group(1)) == budget and (weights is None or agreed == weights):
        return
    if not session_id:
        why = "대화 ID가 없어 사람의 확정 기록을 확인할 수 없습니다"
    elif found and int(found.group(1)) != budget:
        why = f"사람이 확정한 개수는 {found.group(1)}개인데 {budget}개를 요청했습니다"
    elif found:
        said = S.weights_text(agreed) if agreed else "읽을 수 없는 값"
        why = f"사람이 확정한 가중치({said})와 요청한 가중치({S.weights_text(weights)})가 다릅니다"
    elif last:
        why = "사람이 확정하지 않았거나 취소했습니다"
    else:
        why = "이 분석에 대한 사람의 개수 확정 기록이 없습니다"
    write_event({"session_id": session_id, "tool": "select_demos", "event": "gate_refused",
                 "run_id": analysis_run_id, "budget": budget, "reason": why})
    raise ValueError(f"{why}. 확인 화면에서 개수와 가중치를 확정한 뒤에만 선별합니다")


def _latest_tool_run(session_id: str, tool: str) -> str | None:
    """이 대화에서 도구가 마지막으로 만든 run_id."""
    if not EVENTS_PATH.exists():
        return None
    found = None
    for line in EVENTS_PATH.read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        if e.get("session_id") == session_id and e.get("tool") == tool and e.get("event") == "tool_end" and e.get("run_id"):
            found = e["run_id"]
    return found


def _unreviewed_select(session_id: str) -> str | None:
    """이 대화에서 select_demos가 만든 run_id 중 아직 검수하지 않은 가장 최근 것."""
    if not EVENTS_PATH.exists():
        return None
    made, reviewed = [], set()
    for line in EVENTS_PATH.read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        if e.get("session_id") != session_id:
            continue
        if e.get("tool") == "select_demos" and e.get("event") == "tool_end" and e.get("run_id"):
            made.append(e["run_id"])
        elif e.get("event") == "review":
            reviewed.add(e.get("reviewed_run_id"))
    pending = [r for r in made if r not in reviewed]
    return pending[-1] if pending else None


@mcp.tool()
def review_selection(session_id: str | None = None, run_id: str | None = None) -> dict[str, Any]:
    """select_demos 결과를 저장된 파일로 다시 검사한다 (검수자). 에이전트가 보고한 내용은 보지 않는다.

    session_id: 대화 ID. 이 대화에서 아직 검수하지 않은 가장 최근 선별 결과를 검사한다.
    run_id: 특정 선별 결과를 지정할 때 (선택).
    반환: verdict(pass / revise / none), issues, warnings, 선택 수·총 프레임, 비교 묶음, 학습 계획(예상 시간).
    이번 대화에서 선별한 결과가 없으면 verdict가 none이다.
    """
    _check_session(session_id)
    if run_id is None and session_id is None:
        raise ValueError("session_id나 run_id 중 하나는 필요하다")

    def work() -> dict:
        target = run_id or _unreviewed_select(session_id)
        if target is None:
            return {"verdict": "none", "run_id": None, "detail": "이번 대화에서 검수할 선별 결과가 없음"}
        run_dir = _run_dir(target)
        if not (run_dir / "selection.json").exists():
            raise ValueError(f"{target}는 select_demos 결과가 아니다")
        result = R.review(run_dir, RUNS_ROOT)
        write_event({"session_id": session_id, "tool": "review_selection", "event": "review",
                     "reviewed_run_id": target, "verdict": result["verdict"],
                     "issues": [i["check"] for i in result["issues"]]})
        return result

    return _traced("review_selection", {"run_id": run_id}, session_id, work)


def _latest_in_session(session_id: str, event: str, key: str, verdict: str | None = None) -> str | None:
    if not EVENTS_PATH.exists():
        return None
    found = None
    for line in EVENTS_PATH.read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        if e.get("session_id") == session_id and e.get("event") == event and (verdict is None or e.get("verdict") == verdict):
            found = e.get(key) or found
    return found


@mcp.tool()
def train_evaluate(stage: str, run_id: str | None = None, session_id: str | None = None) -> dict[str, Any]:
    """학습 계획과 학습 결과. 학습 자체는 하지 않는다 (사용자가 학습 키트로 자기 환경에서 한다).

    stage: "prepare" = 검수를 통과한 선별 결과로 학습 계획(묶음 5개, 같은 설정)을 만든다.
           "collect" = 등록된 학습 결과를 읽어 묶음별 성공률 비교표와 1주차 성공 기준 판정을 돌려준다.
    run_id: 선별 결과의 run_id (선택). 없으면 이 대화의 최근 결과를 쓴다
            (prepare는 검수 pass를 받은 최근 선별, collect는 최근에 준비한 계획).
    session_id: 대화 ID.
    학습 설정(알고리즘, epoch, 롤아웃 횟수)은 파일럿으로 정한 값으로 고정되어 있어 바꿀 수 없다.
    """
    _check_session(session_id)
    if stage not in ("prepare", "collect"):
        raise ValueError('stage는 "prepare" 또는 "collect"')

    def work() -> dict:
        target = run_id or None  # Dify에서 빈 값으로 고정해 보내면 이 대화의 최근 결과를 쓴다
        if target is None and session_id:
            target = (_latest_in_session(session_id, "review", "reviewed_run_id", "pass") if stage == "prepare"
                      else _latest_in_session(session_id, "prepared", "run_id"))
        if target is None:
            return {"status": "no_target", "detail": "이 대화에서 대상 선별 결과(또는 학습 계획)를 찾지 못함"}
        run_dir = _run_dir(target)
        if stage == "prepare":
            out = T.prepare(run_dir, RUNS_ROOT)
            write_event({"session_id": session_id, "tool": "train_evaluate", "event": "prepared",
                         "run_id": target, "fingerprint": out["fingerprint"]})
            return out
        return T.collect(run_dir)

    return _traced(f"train_evaluate.{stage}", {"run_id": run_id}, session_id, work)


@mcp.tool()
def build_kit(run_id: str | None = None, session_id: str | None = None) -> dict[str, Any]:
    """검수를 통과한 선별 결과로 학습 키트를 만든다. 사용자가 자기 환경(Colab, Kaggle, 리눅스 서버)에서 학습한다.

    run_id: 선별 결과의 run_id (선택). 없으면 이 대화에서 검수 pass를 받은 최근 선별.
            이 대화에서 선별하고 검수 pass를 받은 결과만 키트로 만든다.
    반환: 키트 파일 목록(고른 데이터 파일, 학습 설정, 노트북 "선별 데이터로 학습"·"선별·무작위·전체 비교 학습"·"빠른 시험"·"확인 학습", 사용법),
    내려받기 주소, 묶음 하나의 예상 학습 시간. 학습 계획이 없으면 먼저 만든다.
    """
    _check_session(session_id)

    def work() -> dict:
        events = _events(session_id) if session_id else []
        made = {e.get("run_id") for e in events if e.get("tool") == "select_demos" and e.get("event") == "tool_end"}
        passed = [e.get("reviewed_run_id") for e in events if e.get("event") == "review" and e.get("verdict") == "pass"
                  and e.get("reviewed_run_id") in made]
        target = run_id or (passed[-1] if passed else None)
        if not target or target not in passed:
            return {"status": "no_target", "detail": "이 대화에서 확정하고 선별해 검수를 통과한 결과가 없다"}
        run_dir = _run_dir(target)
        if not (run_dir / "plan" / "plan.json").exists():
            out = T.prepare(run_dir, RUNS_ROOT)
            write_event({"session_id": session_id, "tool": "build_kit", "event": "prepared",
                         "run_id": target, "fingerprint": out["fingerprint"]})
        kit = K.build_kit(run_dir)
        write_event({"session_id": session_id, "tool": "build_kit", "event": "kit", "run_id": target,
                     "fingerprint": kit["fingerprint"]})
        return {"status": "ok", **kit, "download": f"/api/kit/{target}/<파일 이름>"}

    _require_not_stopped(session_id, "build_kit", run_id)
    return _traced("build_kit", {"run_id": run_id}, session_id, work)


@mcp.tool()
def judge_results(file_name: str | None = None, session_id: str | None = None) -> dict[str, Any]:
    """사용자가 학습 키트로 학습한 뒤 올린 결과 파일을 판정한다.

    file_name: 웹에서 올린 결과 파일 이름 (선택). 없으면 이 대화에서 가장 최근에 판정한 결과를 돌려준다.
    반환: kind "effect"(선별·무작위·전체를 학습한 결과 → 선별 효과 판정: 무작위보다 나은지, 전체 대비 하락 5%p 이내인지)
    또는 kind "check"(선별만 학습 → 결과 확인: 성공률과 근거표의 비슷한 실험, 판정하지 않음),
    kind "quick"(빠른 시험: 30번 시험, 5%p 하락 판정 안 함), kind "confirm"(확인 학습: 확인용, 판정 아님), 묶음별 성공률.
    """
    _check_session(session_id)

    def work() -> dict:
        if file_name:
            if not RESULT_NAME_RE.match(file_name):
                raise ValueError("file_name은 올린 결과 파일 이름(영문·숫자·_.-, .json)만 받는다")
            path = (RESULT_UPLOAD_ROOT / file_name).resolve()
            if path.parent != RESULT_UPLOAD_ROOT.resolve() or not path.is_file():
                raise ValueError(f"올린 결과 파일을 찾을 수 없음: {file_name}")
            doc = json.loads(path.read_text(encoding="utf-8"))
            res = J.judge(doc, RUNS_ROOT)
            saved = J.save(doc, res, RUNS_ROOT, session_id)
            write_event({"session_id": session_id, "tool": "judge_results", "event": "judged", "run_id": res["run_id"],
                         "kind": res["kind"], "judgement_path": str(saved)})
            return res
        last = _latest_in_session(session_id, "judged", "judgement_path") if session_id else None
        if not last:
            return {"status": "no_result", "detail": "이 대화에서 올린 학습 결과가 없습니다. 학습 키트로 학습한 뒤 결과 파일을 웹 화면에 올리면 판정합니다"}
        return json.loads(Path(last).read_text(encoding="utf-8"))

    return _traced("judge_results", {"file_name": file_name}, session_id, work)


@mcp.tool()
def ragas_eval(run: str, limit: int = 3, session_id: str | None = None) -> dict[str, Any]:
    """저장한 답(eval/results/<run>/answers.jsonl)을 RAGAS 4지표로 채점한다. 판사 모델을 부르므로 돈이 든다.

    run: 채점할 실행 이름 (예: baseline). limit: 채점할 문항 수 (1~60).
    처음 부르면 채점하지 않고 예상 비용만 돌려준다 (status "cost_estimate"). 사람이 그 비용을 승인한 기록이 있을 때만 채점한다.
    반환: 지표별 평균(faithfulness, answer_relevancy, context_precision, context_recall)과 실제 든 비용.
    """
    _check_session(session_id)
    if not RUN_NAME_RE.match(run):
        raise ValueError("run은 영문, 숫자, -, _ 40자 이내")

    def work() -> dict:
        est = RC.estimate(run, limit)
        ok = [e for e in (_events(session_id) if session_id else [])
              if e.get("tool") == "approval_bridge" and e.get("event") == "cost_approved" and e.get("kind") == "ragas"
              and e.get("eval_run") == run and e.get("limit") == limit and est["estimated_usd"] <= e.get("max_usd", 0)]
        if not ok:
            write_event({"session_id": session_id, "tool": "ragas_eval", "event": "cost_estimate", **est})
            return {"status": "cost_estimate", **est,
                    "detail": "채점은 사람이 이 비용을 승인한 뒤에만 한다. 승인 이슈의 제안 댓글에 "
                              f"'ragas_eval {run} {limit}문항 상한 N달러'를 적어 사람 승인을 받는다"}
        proc = subprocess.run([str(RAGAS_PY), "-X", "utf8", "-m", "eval.score_ragas", "--run", run, "--limit", str(limit)],
                              cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", timeout=1200)
        if proc.returncode != 0:
            raise RuntimeError(f"채점 실패(코드 {proc.returncode}): {proc.stderr[-400:]}")
        summary = json.loads((RC.RESULTS / run / f"summary_limit{limit}.json").read_text(encoding="utf-8"))
        write_event({"session_id": session_id, "tool": "ragas_eval", "event": "scored", "eval_run": run,
                     "cost_usd": summary.get("cost_usd_by_key_usage")})
        return {"status": "ok", "eval_run": run, "questions": summary["questions"],
                "cost_usd": summary.get("cost_usd_by_key_usage"),
                "metrics": {m: v["mean"] for m, v in summary["metrics"].items()}}

    return _traced("ragas_eval", {"run": run, "limit": limit}, session_id, work)


@mcp.tool()
def log_event(stage: str, event: str, detail: str = "", run_id: str | None = None,
              session_id: str | None = None) -> dict[str, Any]:
    """에이전트 실행 기록을 남긴다 (예: 검수 결과, 사람 승인/거부, 최종 보고).

    stage: 단계 이름 (예: "review", "approval", "report").
    event: 무슨 일이 있었는지 짧게 (예: "pass", "approved", "rejected").
    detail: 설명 (2000자 이내).
    run_id: 관련 실행 ID (선택). session_id: 같은 대화의 호출을 묶는 ID (선택).
    """
    _check_session(session_id)
    if EMP.is_employee_session(session_id):
        raise ValueError("직원(PC-) 대화에서는 log_event를 쓸 수 없다. 사람 승인 기록은 승인 다리만 남긴다")
    if run_id is not None:
        _run_dir(run_id)
    if len(stage) > 50 or len(event) > 100:
        raise ValueError("stage는 50자, event는 100자 이내")
    write_event({"session_id": session_id, "tool": "log_event", "event": "agent_log", "stage": stage,
                 "agent_event": event, "run_id": run_id, "detail": detail[:MAX_DETAIL]})
    return {"ok": True}


if __name__ == "__main__":
    print(f"[curation-tools] http://{HOST}:{PORT}/mcp (Dify: http://host.docker.internal:{PORT}/mcp)")
    mcp.run(transport="streamable-http")
