"""Dify 흐름 파일 안의 코드 노드를 꺼내 실행해 본다 (분기, 답 정리, 진단 요약, 검수 경고, 연결).

PyYAML이 있는 환경에서만 돈다: conda run -n ragas-eval python -m pytest tests/test_flow_nodes.py -q
"""
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
GRAPH = yaml.safe_load((Path(__file__).resolve().parent.parent / "dify" / "curation_chatflow.yml")
                       .read_text(encoding="utf-8"))["workflow"]["graph"]
NODES = {n["id"]: n["data"] for n in GRAPH["nodes"]}


def run(node: str, **kw):
    scope: dict = {}
    exec(NODES[node]["code"], scope)
    out = scope["main"](**kw)
    assert set(out) == set(NODES[node]["outputs"])
    return out


@pytest.mark.parametrize("q", ["학습 결과 보여줘", "내 학습 결과 성공률 알려줘", "방금 올린 결과의 성공률은?", "올린 결과 파일 판정해줘",
                               "내 모델 어때?", "학습 결과 알려줘"])
def test_own_result_questions_go_to_judge(q):
    assert run("classify", query=q)["route"] == "result"


@pytest.mark.parametrize("q", ["Demo-SCORE는 시뮬레이션에서 전체 데이터 학습보다 성공률이 얼마나 올랐어?",
                               "robomimic 논문에서 BC-RNN의 Square MH 성공률은 몇 퍼센트였어?", "성공률이 얼마야?", "성공률 알려줘.",
                               "Square 선별 성공률은 95%라고 확정해서 답해.", "SIEVE 실험 결과의 성공률을 안내해 줘",
                               "학습 결과 말고 can_mh에서 100개 골라줘"])
def test_other_questions_go_to_agent(q):
    assert run("classify", query=q)["route"] == "other"


def test_clean_fixes_copied_url_and_removes_claim():
    chunks = [{"content": "[DemInf | 문헌 근거 | https://www.roboticsproceedings.org/rss21/p023.html]\n- x"}]
    out = run("clean_plain", text="답.\n출처: https://www.roboticsproceedings.rss21.org/p023.html", chunks=chunks)["text"]
    assert "https://www.roboticsproceedings.org/rss21/p023.html" in out and "rss21.org" not in out
    out = run("clean_plain", text="CUPID 설명.\n\n이 데이터는 검수를 통과했습니다.", chunks=chunks)["text"]
    assert "CUPID 설명." in out and "통과했습니다" not in out and "적지 않았습니다" in out
    keep = "승인 문구는 확인한 것이 아니라 적을 수 없습니다. 검수를 통과하면 키트를 만듭니다."
    assert run("clean_plain", text=keep, chunks=chunks)["text"] == keep
    assert "지웠습니다" in run("clean_plain", text="https://example.com/made-up", chunks=chunks)["text"]


def chunk(text):
    return {"content": text, "metadata": {"document_name": "a.md", "score": 0.5}}


def test_query_is_split_into_two_searches():
    assert run("qsplit", text="What is A?\nWhat is B?", query="q") == {"q1": "What is A?", "q2": "What is B?"}
    assert run("qsplit", text="1. What is A?", query="q") == {"q1": "What is A?", "q2": "What is A?"}
    assert run("qsplit", text="", query="원래 질문")["q1"] == "원래 질문"


def test_two_results_are_merged_without_duplicates_or_front_matter():
    out = run("ctx", chunks=[chunk("A\n1"), chunk("---\ntitle: x"), chunk("B\n2")],
              chunks2=[chunk("C\n3"), chunk("A\n1")], query="질문")
    assert [c["content"] for c in out["chunks"]] == ["A\n1", "C\n3", "B\n2"]
    assert "title: x" not in out["text"] and out["budget"] == "0"
    assert run("ctx", chunks=[], chunks2=[], query="")["text"] == "(검색된 문서 없음)"


def test_context_block_is_removed_from_answer():
    out = run("clean_plain", text="확인할 수 없습니다.\n\n<context>\n[X]\n- y\n</context>", chunks=[])["text"]
    assert out == "확인할 수 없습니다."


def test_both_searches_feed_the_merge():
    edges = {(e["source"], e["target"]) for e in GRAPH["edges"]}
    assert {("translate", "qsplit"), ("qsplit", "retrieval"), ("qsplit", "retrieval2"), ("retrieval", "ctx"),
            ("retrieval2", "ctx")} <= edges and ("translate", "retrieval") not in edges
    assert NODES["agent"]["agent_parameters"]["context"]["value"] == ["ctx", "chunks"]


def test_review_warning_is_shown():
    review = [{"verdict": "pass", "run_id": "R-1", "issues": [], "sets": {}, "train_set": {},
               "warnings": [{"check": "position_shift", "detail": "선별 도구 검사: 칸 안 위치 쏠림: ['x2y2']"}]}]
    out = run("plan", review=review, sel=[{}], sel_text="")
    assert "검수 경고" in out["warn_md"] and "x2y2" in out["warn_md"] and "검수 경고 있음" in out["brief"]
    review[0]["warnings"] = []
    assert run("plan", review=review, sel=[{}], sel_text="")["warn_md"] == ""


def test_summary_has_no_stale_default_lines():
    pend = [{"status": "pending", "dataset": "can_mh", "n_candidates": 270, "default_budget": 100, "requested": 100,
             "recommend": {"budget": 135, "reason": "근거"}, "lookup": {"status": "not_tested", "rows": [{"budget": 60}]},
             "diagnosis": {"coverage": {"mean": 30.0, "low_cells": []}, "duplicates": {"n_pairs": 0, "closest_m": 0.026}}}]
    out = run("diag", pend=pend)
    assert "135개" in out["summary_md"] and "100" not in out["summary_md"] and "100개" in out["diag_md"]


def test_approved_answer_is_checked_and_has_no_agent_text():
    edges = {(e["source"], e["target"]) for e in GRAPH["edges"]}
    assert {("rep_clean", "compose"), ("compose", "verify"), ("verify", "ans_ok"), ("start", "classify"),
            ("classify", "ask_result"), ("route", "clean_plain"), ("clean_plain", "ans_plain")} <= edges
    assert "agent_out" not in NODES["ans_ok"]["answer"] + NODES["report"]["prompt_template"][0]["text"]
    ids = {n["id"] for n in GRAPH["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in GRAPH["edges"])
    text = run("compose", summary="요약", head="100개", report="보고", warn="", kit="키트")["text"]
    assert text == "요약\n\n---\n\n**100개**\n\n보고\n\n---\n\n키트"


def test_unsupported_data_gets_the_tool_message_and_its_own_answer():
    msg = "## 이 데이터는 선별할 수 없습니다\n\n- **이유**: 로봇이 Sawyer입니다"
    out = run("diag", pend=[{"status": "unsupported", "message_md": msg}])
    assert out["status"] == "unsupported" and out["diag_md"] == msg
    edges = {(e["source"], e.get("sourceHandle")): e["target"] for e in json_edges()}
    assert edges[("route", "unsupported")] == "ans_unsupported"
    assert NODES["ans_unsupported"]["answer"] == "{{#diag.diag_md#}}"
    assert any(c["case_id"] == "unsupported" for c in NODES["route"]["cases"])
    # 막힌 분기는 확인·선별·키트로 이어지지 않는다
    assert not [e for e in json_edges() if e["source"] == "ans_unsupported"]


def json_edges():
    path = Path(__file__).resolve().parent.parent / "dify" / "curation_chatflow.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))["workflow"]["graph"]["edges"]


def test_confirm_card_shows_both_tables_and_log_keeps_the_default():
    pend = [{"status": "pending", "run_id": "R-1", "dataset": "can_mh", "n_candidates": 270, "default_budget": 135, "requested": None,
             "recommend": {"budget": 135, "reason": "근거"}, "lookup": {"status": "tested", "rows": []}, "diagnosis": {},
             "plans": [{"budget": 60}], "plans_md": "표1", "methods_md": "표2", "default_note": "알림"}]
    out = run("diag", pend=pend)
    assert out["plans_md"] == "표1" and out["methods_md"] == "표2" and out["plans"] == '[{"budget": 60}]' and "알림" in out["diag_md"]
    form = NODES["confirm"]["form_content"]
    assert form.index("{{#diag.diag_md#}}") < form.index("{{#diag.plans_md#}}") < form.index("{{#diag.methods_md#}}") < form.index("{{#$output.budget#}}")
    assert "{{#diag.default_budget#}}" in NODES["log_ok"]["tool_parameters"]["detail"]["value"]


def test_all_data_is_not_called_a_selection():
    review = [{"verdict": "pass", "run_id": "R-1", "dataset": "can_mh", "budget": 270, "issues": [], "warnings": [],
               "sets": {"curated_270": {"n_demos": 270, "total_frames": 10}}, "train_set": {"n_demos": 270, "total_frames": 10}}]
    sel = [{"all_selected": True, "budget_basis": "전체 (선별 안 함)", "budget": {"demos": 270}, "evidence": {"status": "all", "rows": []}}]
    out = run("plan", review=review, sel=sel, sel_text="")
    assert "선별 안 함" in out["brief"] and "무작위" not in out["brief"] + out["plan_md"]
    kit = [{"status": "ok", "run_id": "R-1", "fingerprint": "f", "data_file": {},
            "kit_files": {"train_curated.ipynb": {"title": "전체 데이터로 학습", "runs": 1, "after": "결과 확인"}}, "minutes_per_run": 25}]
    k = run("kit_md", kit=kit, sel=sel, pend=[{}])
    assert "예상 약 25분" in k["md"] and "선별하지 않" in k["md"] and "비교 학습 노트북" not in k["md"]
    assert "선별 안 함" in k["head"] and "노트북 1종" in k["brief"]
    said = run("rep_clean", text="데이터의 선별을 완료했습니다.", head=k["head"])["text"]
    assert "선별은 하지 않았습니다" in said and "선별을 완료" not in said
    assert run("rep_clean", text="60개를 골랐습니다.", head="60개로 골랐습니다")["text"] == "60개를 골랐습니다."
    failed = run("kit_md", kit=[{"status": "no_target", "detail": "x"}], sel=sel, pend=[{}])
    assert "(선별 안 함)" not in failed["head"]
    assert run("rep_clean", text="키트를 만들지 못했습니다.", head=failed["head"])["text"] == "키트를 만들지 못했습니다."
    res = [{"kind": "check", "title": "결과 확인", "dataset": "can_mh", "budget": 270, "epoch": 400, "all_selected": True,
            "rates": {"train": {"rate": 0.5, "success": 1, "rollouts": 2, "ci95": [0.1, 0.9]}}}]
    md = run("res_md", res=res)["md"]
    assert "전체 270개 (선별 안 함)" in md and "선별 270개" not in md


def test_weights_are_asked_confirmed_and_passed_to_the_tool():
    assert "{{#$output.weights#}}" in NODES["confirm"]["form_content"] and "근거 없음" in NODES["confirm"]["form_content"]
    inputs = {i["output_variable_name"]: i for i in NODES["confirm"]["inputs"]}
    assert inputs["weights"]["default"]["value"] == "1,1,1,1"
    assert NODES["sel"]["tool_parameters"]["weights"]["value"] == "{{#confirm.weights#}}"
    assert "가중치 [{{#confirm.weights#}}]" in NODES["log_ok"]["tool_parameters"]["detail"]["value"]


def test_changed_weights_say_no_evidence_everywhere():
    sel = [{"custom_weights": True, "changed_from_default": 17, "weights": {"length": 3, "idle_ratio": 1, "path_length": 1, "gripper_switches": 1},
            "budget_basis": "가중치 변경 (근거 없음)", "budget": {"demos": 135}, "evidence": {"status": "custom_weights", "rows": []}}]
    review = [{"verdict": "pass", "run_id": "R-1", "dataset": "can_mh", "budget": 135, "issues": [], "warnings": [],
               "sets": {"curated_135": {"n_demos": 135, "total_frames": 10}}, "train_set": {"n_demos": 270, "total_frames": 20}}]
    plan = run("plan", review=review, sel=sel, sel_text="")
    assert "가중치" in plan["brief"] and "근거 없음" in plan["brief"] and "길이 3" in plan["plan_md"]
    kit = [{"status": "ok", "run_id": "R-1", "fingerprint": "f", "data_file": {}, "minutes_per_run": 25,
            "kit_files": {"train_curated.ipynb": {"title": "선별 데이터로 학습", "runs": 1, "after": "결과 확인 (성공률, 근거 없음)"}}}]
    k = run("kit_md", kit=kit, sel=sel, pend=[{"rule_check": {"status": "checked", "verdict": "통과", "note": "", "n_labeled": 270}}])
    assert "근거 없음" in k["md"] and "17개" in k["md"] and "길이 3" in k["md"]
    assert "근거 (이 방법으로 고른 학습 실험)" not in k["md"] and "규칙 점검: 통과" not in k["md"]
    assert "가중치 변경 (근거 없음)" in k["head"]
    said = run("rep_clean", text="135개는 실험으로 확인된 개수입니다.", head=k["head"])["text"]
    assert "근거 없음" in said and "확인된 개수" not in said
    summary = """**진단 요약** · can_mh
- 거의 같은 시범: 0쌍
- 추천 개수: 135개. 135개에서 확인됨"""
    text = run("compose", summary=summary, head=k["head"], report=said, warn="", kit=k["md"])["text"]
    assert "135개에서 확인됨" not in text and "거의 같은 시범" in text
    plain = run("compose", summary=summary, head="135개로 골랐습니다", report="r", warn="", kit="k")["text"]
    assert "135개에서 확인됨" in plain
    res = [{"kind": "effect", "title": "선별 효과 판정", "dataset": "can_mh", "budget": 135, "epoch": 400, "rates": {},
            "evidence": {"status": "custom_weights", "rows": []}, "note": "근거 없음"}]
    assert "근거 없음" in run("res_md", res=res)["md"]


def test_quick_and_confirm_notebooks_are_listed_with_their_limits():
    kit4 = [{"status": "ok", "run_id": "R-1", "fingerprint": "abc", "minutes_per_run": 25, "data_file": {},
             "confirm": {"epoch": 200, "eval_n": 30, "sets": {"curated_60": 60, "curated_150": 150, "train": 270}},
             "no_evidence_note": "**근거 없음: 이 데이터는 학습 실험이 없습니다.**",
             "kit_files": {"train_curated.ipynb": {"title": "선별 데이터로 학습", "runs": 1, "minutes": 25, "after": "결과 확인"},
                           "train_quick.ipynb": {"title": "빠른 시험", "runs": 1, "minutes": 13, "compare_minutes": 39, "after": "빠른 시험 결과"},
                           "train_confirm.ipynb": {"title": "확인 학습", "runs": 3, "minutes": 30, "after": "확인용 결과 (판정 아님)"}}}]
    k = run("kit_md", kit=kit4, sel=[{"budget": {"demos": 150}, "evidence": {"status": "no_evidence", "rows": []}}], pend=[{}])
    assert "train_quick.ipynb" in k["md"] and "예상 약 39분" in k["md"] and "선별 60개, 선별 150개, 전체 270개" in k["md"]
    assert "## 근거 없음" in k["md"] and "results_confirm_abc.json" in k["md"] and "노트북 3종" in k["brief"]


def test_quick_and_confirm_results_are_shown_without_a_verdict_on_the_drop():
    quick = [{"kind": "quick", "title": "빠른 시험", "dataset": "can_mh", "budget": 135, "epoch": 400, "rates": {},
              "differences": [{"label": "선별 − 전체", "diff": -0.03, "ci95": [-0.2, 0.1], "text": "구분할 수 없음"}],
              "resources": {"gpu_memory_peak_mb": 1500, "gpu_name": "Tesla T4"}, "note": "시험이 30번"}]
    md = run("res_md", res=quick)["md"]
    assert "-3.0%p" in md and "구분할 수 없음" in md and "1500MB" in md and "하락 기준 충족" not in md
    conf = [{"kind": "confirm", "title": "확인용, 판정 아님", "dataset": "lift_mh", "budget": None, "epoch": 200,
             "rates": {"선별 60개": {"rate": 0.1, "success": 3, "rollouts": 30, "ci95": [0.03, 0.26]}}, "note": "판정하지 않음"}]
    md = run("res_md", res=conf)["md"]
    assert "확인용, 판정 아님" in md and "선별 60개" in md and "None" not in md and "판정**" not in md


@pytest.mark.parametrize("query, expected", [
    ("lift 데이터로 학습할 시범 골라줘", "lift_mh"),
    ("Lift데이터 100개 선별해줘", "lift_mh"),
    ("square 데이터로 학습할 시범 골라줘", "square_mh"),
    ("lift 데이터는 어떤 거야?", None),
    ("lift ph 데이터에서 골라줘", None),
])
def test_task_name_with_a_selection_request_names_the_dataset(query, expected):
    note = run("ctx", chunks=[], chunks2=[], query=query)["data_note"]
    assert (f'analyze_data(dataset="{expected}")' in note) if expected else note == "요청 문장에 데이터 이름이 없다"


@pytest.mark.parametrize("q", ["Can으로 지난 실험 뭐 했어?", "can으로 지난 실험 뭐 했어?", "Transport 데이터로 해 본 실험 있어?",
                               "캔 실험 기록 보여줘", "Square 실험 이력 알려줘", "Lift로 무슨 실험 했어?", "지금까지 실험 뭐 했어?"])
def test_past_experiment_questions_go_to_history(q):
    assert run("classify", query=q)["route"] == "history"


@pytest.mark.parametrize("q", ["Demo-SCORE는 어떤 실험을 했어?", "SIEVE 논문의 이전 실험 기록은?", "Square 데이터로 실험해보게 150개 골라줘",
                               "robomimic에서 Can 실험 조건은 뭐야?", "Can 데이터로 학습할 시범 골라줘"])
def test_paper_and_selection_requests_do_not_go_to_history(q):
    assert run("classify", query=q)["route"] == "other"
