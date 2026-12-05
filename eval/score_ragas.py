"""저장한 답(eval/results/<run>/answers.jsonl)을 RAGAS 4지표로 채점한다 (A2). 답이 있는 문항(single, multi)만.

실행 (curation-agent 폴더, conda env ragas-eval):
  python -m eval.score_ragas --run baseline --limit 3            3문항 시험: 실제 비용으로 전체 비용을 추정
  python -m eval.score_ragas --run baseline --repeat 3           전부, 같은 답을 3번 채점
  python -m eval.score_ragas --run baseline --refill            실패한 점수만 다시 채점
  python -m eval.score_ragas --run baseline --dry-run            채점 없이 입력만 확인 (키 불필요)

키: eval/.env의 OPENROUTER_API_KEY (git에 올리지 않음) 또는 환경 변수. 키는 출력하지 않는다.
판사 모델과 임베딩은 아래 상수로 고정한다. 바꾸면 그 전 점수와 비교하지 않는다 (14주차 p19).
검색된 근거가 없는 답은 빈 근거 하나로 채점한다 (맥락 지표는 0이 된다).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import statistics
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
QUESTIONS = REPO / "eval" / "questions.jsonl"
RESULTS = REPO / "eval" / "results"
ENV_FILE = REPO / "eval" / ".env"
BASE_URL = "https://openrouter.ai/api/v1"
JUDGE_MODEL = "openai/gpt-4.1-mini"
EMBED_MODEL = "openai/text-embedding-3-large"
SAME_LANGUAGE = " Write the generated question in the same language as the given answer."
METRICS = ["faithfulness", "answer_relevancy", "context_precision", "context_recall"]


def load_samples(run: str, limit: int | None = None, questions_file: Path = QUESTIONS) -> list[dict]:
    """채점할 입력. 답이 있는 문항의 첫 번째 생성 답을 쓴다. 실패한 답이 있으면 알리고 멈춘다."""
    q = {x["id"]: x for x in map(json.loads, questions_file.read_text(encoding="utf-8").splitlines()) if x["answerable"]}
    path = RESULTS / run / "answers.jsonl"
    latest = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["rep"] == 1 and r["id"] in q:
            latest[r["id"]] = r
    ids = [i for i in q if i in latest]
    bad = [i for i in ids if latest[i]["status"] != "succeeded" or not latest[i]["answer"]]
    if bad:
        print("답이 없는 문항(채점에서 빼고 따로 보고):", bad)
    ids = [i for i in ids if i not in bad]
    missing = [i for i in q if i not in latest]
    if missing:
        print(f"아직 답을 만들지 않은 문항 {len(missing)}개:", missing[:10])
    return [{"id": i, "user_input": q[i]["question"], "reference": q[i]["reference"], "response": latest[i]["answer"],
             "retrieved_contexts": [c["content"] for c in latest[i]["contexts"]] or [""]} for i in ids[:limit]]


def api_key() -> str:
    if os.environ.get("OPENROUTER_API_KEY"):
        return os.environ["OPENROUTER_API_KEY"]
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith("OPENROUTER_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def key_usage(key: str) -> float:
    """이 키로 지금까지 쓴 금액(USD). 채점 전후 차이가 실제 비용이다 (같은 때 Dify가 같은 키를 쓰면 섞인다)."""
    import httpx

    r = httpx.get(f"{BASE_URL}/key", headers={"Authorization": f"Bearer {key}"}, timeout=20)
    r.raise_for_status()
    return float(r.json()["data"]["usage"])


def build_metrics(key: str):
    from langchain_openai import ChatOpenAI, OpenAIEmbeddings
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import AnswerRelevancy, Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall

    llm = LangchainLLMWrapper(ChatOpenAI(model=JUDGE_MODEL, api_key=key, base_url=BASE_URL, temperature=0),
                              bypass_n=True)
    emb = LangchainEmbeddingsWrapper(OpenAIEmbeddings(model=EMBED_MODEL, api_key=key, base_url=BASE_URL,
                                                      check_embedding_ctx_length=False))
    relevancy = AnswerRelevancy()
    # 기본 지시문은 영어라 역생성 질문이 영어가 되면 한국어 질문과의 유사도가 낮게 나온다. 측정 전에 고정한다
    relevancy.question_generation.instruction += SAME_LANGUAGE
    metrics = [Faithfulness(), relevancy, LLMContextPrecisionWithReference(name="context_precision"), LLMContextRecall()]
    return metrics, llm, emb


def summarize(reps: list[list[dict]]) -> dict:
    """반복별 문항 점수에서 지표별 평균, 반복 사이의 범위, 문항 분포(중앙값, 하위 10%)를 낸다."""
    out = {}
    for m in METRICS:
        means, per_q, failed = [], {}, 0
        for rows in reps:
            vals = []
            for r in rows:
                v = r.get(m)
                if v is None or (isinstance(v, float) and math.isnan(v)):
                    failed += 1
                    continue
                vals.append(v)
                per_q.setdefault(r["id"], []).append(v)
            if vals:
                means.append(statistics.fmean(vals))
        q = sorted(statistics.fmean(v) for v in per_q.values())
        out[m] = {"mean": round(statistics.fmean(means), 4) if means else None,
                  "rep_min": round(min(means), 4) if means else None, "rep_max": round(max(means), 4) if means else None,
                  "median": round(statistics.median(q), 4) if q else None,
                  "p10": round(q[int(0.1 * (len(q) - 1))], 4) if q else None, "n": len(q), "failed_scores": failed}
    return out


def failed(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v))


def score(samples: list[dict], key: str) -> list[dict]:
    """한 번 채점한다. 판사 접속 객체는 부를 때마다 새로 만든다.
    이전 호출의 객체를 다시 쓰면 첫 작업이 'Event loop is closed'로 실패한다 (2026-12-05 baseline 2, 3회째에서 확인)."""
    from ragas import EvaluationDataset, evaluate

    metrics, llm, emb = build_metrics(key)
    data = EvaluationDataset.from_list([{k: v for k, v in s.items() if k != "id"} for s in samples])
    res = evaluate(dataset=data, metrics=metrics, llm=llm, embeddings=emb, raise_exceptions=False)
    return [{"id": s["id"], **{m: sc.get(m) for m in METRICS}} for s, sc in zip(samples, res.scores)]


def refill(run: str, tag: str, samples: list[dict], key: str) -> None:
    """실패한 점수만 같은 답으로 다시 채점해 채우고 요약을 고친다. 이미 있는 점수는 바꾸지 않는다."""
    summary_path = RESULTS / run / f"summary_{tag}.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    before, reps, filled = key_usage(key), [], summary.get("refilled", [])
    for rep in range(1, summary["repeats"] + 1):
        path = RESULTS / run / f"scores_{tag}_rep{rep}.json"
        rows = json.loads(path.read_text(encoding="utf-8"))
        holes = {r["id"]: [m for m in METRICS if failed(r[m])] for r in rows}
        todo = [s for s in samples if holes.get(s["id"])]
        if todo:
            new = {r["id"]: r for r in score(todo, key)}
            for r in rows:
                for m in holes[r["id"]]:
                    if not failed(new[r["id"]][m]):
                        r[m] = new[r["id"]][m]
                        filled.append(f"rep{rep} {r['id']} {m}")
            path.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        reps.append(rows)
    summary["refilled"] = filled
    summary["refill_cost_usd_by_key_usage"] = round(key_usage(key) - before, 5)
    summary["metrics"] = summarize(reps)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--run", required=True)
    p.add_argument("--limit", type=int)
    p.add_argument("--questions", type=Path, default=QUESTIONS)
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--refill", action="store_true", help="저장된 채점에서 실패한 점수만 다시 채점")
    a = p.parse_args()
    samples = load_samples(a.run, a.limit, a.questions)
    print(f"채점 대상 {len(samples)}문항, 반복 {a.repeat}, 판사 {JUDGE_MODEL}, 임베딩 {EMBED_MODEL}")
    if a.dry_run:
        build_metrics("dry-run")
        for s in samples[:3]:
            print(s["id"], "근거", len(s["retrieved_contexts"]), "답", s["response"][:80].replace("\n", " "))
        return
    key = api_key()
    if not key:
        raise SystemExit("OPENROUTER_API_KEY가 없습니다 (eval/.env 파일에 직접 적으세요)")
    if not samples:
        raise SystemExit("채점할 답이 없습니다")
    tag = f"limit{a.limit}" if a.limit else "all"
    if a.refill:
        refill(a.run, tag, samples, key)
        return
    before = key_usage(key)
    reps = []
    for rep in range(1, a.repeat + 1):
        rows = score(samples, key)
        reps.append(rows)
        (RESULTS / a.run / f"scores_{tag}_rep{rep}.json").write_text(
            json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    cost = key_usage(key) - before
    summary = {"run": a.run, "at": dt.datetime.now().isoformat(timespec="seconds"), "judge": JUDGE_MODEL,
               "embedding": EMBED_MODEL, "relevancy_extra_instruction": SAME_LANGUAGE.strip(),
               "questions": len(samples), "repeats": a.repeat, "cost_usd_by_key_usage": round(cost, 5),
               "metrics": summarize(reps)}
    (RESULTS / a.run / f"summary_{tag}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if a.limit:
        total = cost / (len(samples) * a.repeat) * 32 * 3
        print(f"32문항 x 3회 예상 비용: 약 ${total:.2f} (키 사용량 갱신이 늦으면 낮게 나올 수 있음)")


if __name__ == "__main__":
    main()
