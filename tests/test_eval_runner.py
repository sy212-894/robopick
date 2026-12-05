"""평가 실행 도구(eval/run_questions.py)의 기록 추출과 흐름 비교 검사. Dify 없이 돈다."""
import json

from eval import run_questions as R

EVENTS = [
    {"event": "workflow_started", "conversation_id": "c1", "data": {}, "_t": 0.1},
    {"event": "node_finished", "_t": 2.0, "data": {
        "title": "근거 검색", "node_type": "knowledge-retrieval", "status": "succeeded", "elapsed_time": 1.5,
        "outputs": {"result": [{"content": "본문", "metadata": {"document_name": "08_SIEVE.md", "score": 0.9}}]}}},
    {"event": "agent_log", "_t": 3.0, "data": {"label": "CALL analyze_data", "status": "start"}},
    {"event": "agent_log", "_t": 3.5, "data": {"label": "CALL analyze_data", "status": "success"}},
    {"event": "message", "answer": "답", "_t": 4.2},
    {"event": "message_end", "_t": 4.3, "metadata": {"usage": {"total_tokens": 100, "total_price": "0.0003"}}},
    {"event": "workflow_finished", "_t": 4.4, "data": {"status": "succeeded", "outputs": {"answer": "답"}}},
]


def test_parse_events():
    r = R.parse_events(EVENTS)
    assert (r["status"], r["answer"], r["conversation_id"]) == ("succeeded", "답", "c1")
    assert r["contexts"] == [{"doc": "08_SIEVE.md", "score": 0.9, "content": "본문"}]
    assert (r["first_char_s"], r["tokens"], r["cost_usd"]) == (4.2, 100, 0.0003)
    assert r["tools"] == ["analyze_data"]


def test_merged_chunks_replace_raw_retrieval():
    def node(nid, kind, key, text):
        return {"event": "node_finished", "data": {"node_id": nid, "node_type": kind, "outputs": {
            key: [{"content": text, "metadata": {"document_name": "a.md", "score": 0.5}}]}}}

    r = R.parse_events([node("retrieval", "knowledge-retrieval", "result", "x"),
                        node("retrieval2", "knowledge-retrieval", "result", "y"), node("ctx", "code", "chunks", "z")])
    assert [c["content"] for c in r["contexts"]] == ["z"]


def test_parse_paused_and_error():
    assert R.parse_events([{"event": "human_input_required", "data": {}}])["status"] == "paused"
    r = R.parse_events([{"event": "error", "message": "끊김"}])
    assert (r["status"], r["error"], r["cost_usd"]) == ("error", "끊김", None)


def test_compare_graphs():
    g = {"nodes": [{"id": "a", "data": {"title": "A", "code": "1", "dataset_ids": ["x"]}}], "edges": []}
    same = {"nodes": [{"id": "a", "data": {"title": "A", "code": "1", "dataset_ids": ["y"]}}], "edges": []}
    other = {"nodes": [{"id": "a", "data": {"title": "A", "code": "2"}}], "edges": []}
    assert R.compare_graphs(g, same) == []
    assert R.compare_graphs(g, other) == ["A: code"]


def test_failed_records_are_retried(tmp_path):
    p = tmp_path / "answers.jsonl"
    p.write_text("".join(json.dumps(x) + "\n" for x in [
        {"id": "S01", "rep": 1, "status": "succeeded"}, {"id": "S02", "rep": 1, "status": "error"},
        {"id": "I03", "rep": 1, "status": "paused"}]), encoding="utf-8")
    assert R.done_keys(p) == {("S01", 1), ("I03", 1)}


def test_ragas_summary_counts_failures():
    from eval import score_ragas as S

    nan = float("nan")
    rep1 = [{"id": "a", "faithfulness": 1.0, "answer_relevancy": 0.5, "context_precision": 1.0, "context_recall": nan},
            {"id": "b", "faithfulness": 0.0, "answer_relevancy": 0.7, "context_precision": 0.5, "context_recall": 1.0}]
    rep2 = [{**rep1[0], "faithfulness": 0.8}, rep1[1]]
    m = S.summarize([rep1, rep2])
    assert (m["faithfulness"]["mean"], m["faithfulness"]["rep_min"], m["faithfulness"]["rep_max"]) == (0.45, 0.4, 0.5)
    assert (m["context_recall"]["n"], m["context_recall"]["failed_scores"]) == (1, 2)
