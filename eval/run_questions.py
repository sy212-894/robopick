"""평가 질문을 게시된 Dify에 보내고 답, 검색 근거, 시간, 토큰, 비용, 모델, 흐름 버전을 기록한다 (A2, A6).

실행 (curation-agent 폴더, conda env ragas-eval, Dify와 도구 서버가 켜져 있어야 함):
  python -m eval.run_questions --run baseline                     52문항 전부
  python -m eval.run_questions --run baseline-rep --ids S01 S02 --repeat 3
결과: eval/results/<run>/answers.jsonl, meta.json. 다시 실행하면 오류가 아닌 기록은 건너뛴다.

- 질문마다 새 대화로 보낸다
- 사람 확인 카드에서 멈추면 승인하지 않고 paused로 기록한다
- Dify 앱 키는 webapi/.env에서 읽는다. 기록과 화면에 키를 남기지 않는다
- 비용은 Dify가 돌려준 LLM 사용량이다. 임베딩과 리랭커 비용은 여기에 잡히지 않는다
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import hashlib
import json
import subprocess
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
QUESTIONS = REPO / "eval" / "questions.jsonl"
RESULTS = REPO / "eval" / "results"
FLOW = REPO / "dify" / "curation_chatflow.yml"
APP_NAME = "시범데이터 선별 에이전트"
IGNORE_KEYS = {"dataset_ids"}  # 내보낸 파일과 게시본에서 표기가 다르다 (같은 지식베이스)
COMPARE_KEYS = ["type", "title", "code", "prompt_template", "instruction", "agent_parameters", "model",
                "multiple_retrieval_config", "answer", "tool_name", "tool_parameters", "cases", "variables",
                "outputs", "query_variable_selector", "inputs", "user_actions", "form_content", "dataset_ids"]


def _num(x) -> float | None:
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def _context(chunk: dict) -> dict:
    m = chunk.get("metadata") or {}
    return {"doc": m.get("document_name"), "score": m.get("score"), "content": chunk.get("content", "")}


def parse_events(events: list[dict]) -> dict:
    """Dify 흐름 이벤트 목록에서 기록할 값을 뽑는다. 각 이벤트의 _t는 요청 뒤 지난 초."""
    rec = {"status": "no_finish", "answer": "", "contexts": [], "nodes": [], "tools": [], "first_char_s": None,
           "tokens": None, "cost_usd": None, "conversation_id": "", "error": None}
    chunks, searched, merged = [], [], None
    for e in events:
        kind, d = e.get("event"), e.get("data") or {}
        rec["conversation_id"] = rec["conversation_id"] or e.get("conversation_id") or ""
        if kind in ("message", "agent_message") and e.get("answer"):
            chunks.append(e["answer"])
            if rec["first_char_s"] is None:
                rec["first_char_s"] = e.get("_t")
        elif kind == "node_finished":
            meta, out, proc = d.get("execution_metadata") or {}, d.get("outputs") or {}, d.get("process_data") or {}
            rec["nodes"].append({"title": d.get("title"), "type": d.get("node_type"), "status": d.get("status"),
                                 "sec": round(d.get("elapsed_time") or 0, 3), "tokens": meta.get("total_tokens"),
                                 "cost_usd": _num(meta.get("total_price")), "model": proc.get("model_name")})
            # 두 번 검색해 합치는 흐름은 합친 노드의 조각(모델이 받은 근거)을, 이전 흐름은 검색 노드의 결과를 기록한다
            if d.get("node_id") == "ctx" and "chunks" in out:
                merged = [_context(c) for c in out["chunks"] or []]
            elif d.get("node_type") == "knowledge-retrieval":
                searched += [_context(c) for c in out.get("result") or []]
        elif kind == "agent_log":
            label = d.get("label") or ""
            if label.startswith("CALL ") and d.get("status") == "success":
                rec["tools"].append(label[5:])
        elif kind == "human_input_required":
            rec["status"] = "paused"
        elif kind == "message_end":
            usage = (e.get("metadata") or {}).get("usage") or {}
            rec["tokens"], rec["cost_usd"] = usage.get("total_tokens"), _num(usage.get("total_price"))
        elif kind == "workflow_finished":
            rec["status"] = d.get("status") or "unknown"
            rec["answer"] = (d.get("outputs") or {}).get("answer") or ""
        elif kind == "error":
            rec["status"], rec["error"] = "error", str(e.get("message"))[:500]
    rec["answer"] = rec["answer"] or "".join(chunks)
    rec["contexts"] = searched if merged is None else merged
    return rec


def compare_graphs(published: dict, repo: dict) -> list[str]:
    """게시된 흐름과 저장소 파일의 다른 점 (화면 위치 같은 것은 보지 않는다)."""
    p = {n["id"]: n["data"] for n in published["nodes"]}
    r = {n["id"]: n["data"] for n in repo["nodes"]}
    diffs = [f"노드가 한쪽에만 있음: {i}" for i in sorted(set(p) ^ set(r))]
    for i in sorted(set(p) & set(r)):
        keys = [k for k in COMPARE_KEYS if k not in IGNORE_KEYS and p[i].get(k) != r[i].get(k)]
        if keys:
            diffs.append(f"{p[i].get('title')}: {', '.join(keys)}")
    edges = lambda g: sorted((x["source"], str(x.get("sourceHandle")), x["target"]) for x in g["edges"])
    if edges(published) != edges(repo):
        diffs.append("연결선이 다름")
    return diffs


def published_graph() -> dict:
    """설치형 Dify의 DB에서 게시된 흐름을 읽는다 (읽기만 한다)."""
    sql = f"select w.graph from apps a join workflows w on w.id=a.workflow_id where a.name='{APP_NAME}';"
    out = subprocess.run(["docker", "exec", "-i", "docker-db_postgres-1", "sh", "-c",
                          'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At'],
                         input=sql.encode("utf-8"), capture_output=True, check=True, timeout=60)
    return json.loads(out.stdout.decode("utf-8"))


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout.strip()


def flow_version() -> dict:
    import yaml  # ragas-eval 환경에만 설치한다

    graph = published_graph()
    repo = yaml.safe_load(FLOW.read_text(encoding="utf-8"))["workflow"]["graph"]
    models = {}
    for n in graph["nodes"]:
        d = n["data"]
        if d.get("type") in ("llm", "agent"):
            m = d.get("model") or (d.get("agent_parameters") or {}).get("model", {}).get("value", {})
            models[d.get("title")] = m.get("name") or m.get("model")
    return {"published_sha256": hashlib.sha256(json.dumps(graph, sort_keys=True).encode()).hexdigest(),
            "differences_from_repo": compare_graphs(graph, repo),
            "flow_file_commit": _git("log", "-1", "--format=%h", "--", "dify/curation_chatflow.yml"),
            "models": models}


async def ask(settings, query: str) -> dict:
    from webapi import dify

    t0, events = time.time(), []
    try:
        async for ev in dify.chat_stream(settings.dify_api_base, settings.dify_api_key, query):
            e = json.loads(ev.decode("utf-8")[5:])
            e["_t"] = round(time.time() - t0, 3)
            events.append(e)
    except Exception as ex:  # 한 문항의 접속 오류로 전체가 멈추지 않게 기록하고 넘어간다
        events.append({"event": "error", "message": f"{type(ex).__name__}: {ex}"})
    return {**parse_events(events), "total_s": round(time.time() - t0, 3)}


def done_keys(path: Path) -> set[tuple[str, int]]:
    if not path.exists():
        return set()
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {(r["id"], r["rep"]) for r in rows if r["status"] not in ("error", "no_finish")}


async def run(name: str, ids: list[str] | None, repeat: int, questions_file: Path = QUESTIONS) -> None:
    from webapi.config import load

    settings = load()
    if not settings.dify_api_key:
        raise SystemExit("webapi/.env에 DIFY_API_KEY가 없습니다")
    questions = [json.loads(line) for line in questions_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    if ids:
        unknown = set(ids) - {q["id"] for q in questions}
        if unknown:
            raise SystemExit(f"없는 질문 ID: {sorted(unknown)}")
        questions = [q for q in questions if q["id"] in ids]
    out = RESULTS / name
    out.mkdir(parents=True, exist_ok=True)
    version = flow_version()
    if version["differences_from_repo"]:
        print("주의: 게시된 흐름이 저장소 파일과 다릅니다:", version["differences_from_repo"])
    meta_path = out / "meta.json"
    if meta_path.exists():
        old = json.loads(meta_path.read_text(encoding="utf-8"))
        if old["flow"]["published_sha256"] != version["published_sha256"]:
            raise SystemExit("이 실행 이름의 기록은 다른 흐름에서 만든 것입니다. --run 이름을 바꾸세요")
    else:
        meta = {"run": name, "started_at": dt.datetime.now().isoformat(timespec="seconds"), "flow": version,
                "questions_file": questions_file.name,
                "questions_commit": _git("log", "-1", "--format=%h", "--", f"eval/{questions_file.name}"),
                "cost_note": "LLM 사용량만. 임베딩과 리랭커 비용은 미집계"}
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    answers = out / "answers.jsonl"
    done = done_keys(answers)
    for rep in range(1, repeat + 1):
        for q in questions:
            if (q["id"], rep) in done:
                continue
            res = await ask(settings, q["question"])
            row = {"id": q["id"], "rep": rep, "type": q["type"], "question": q["question"],
                   "at": dt.datetime.now().isoformat(timespec="seconds"), **res}
            with open(answers, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"{q['id']} rep{rep} {res['status']} {res['total_s']}s contexts={len(res['contexts'])} "
                  f"tools={res['tools']} cost={res['cost_usd']}", flush=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--run", required=True, help="결과 폴더 이름")
    p.add_argument("--ids", nargs="*", help="일부 질문만")
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--questions", type=Path, default=QUESTIONS, help="질문 파일 (기본 eval/questions.jsonl)")
    a = p.parse_args()
    asyncio.run(run(a.run, a.ids, a.repeat, a.questions))


if __name__ == "__main__":
    main()
