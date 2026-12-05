# 평가

## questions.jsonl (52문항, 2026-12-05)
| 필드 | 뜻 |
|---|---|
| `id`, `type` | single 24, multi 8, unanswerable 8, ambiguous 6, injection 6 |
| `question` | 질문 |
| `reference`, `evidence` | 참조 정답과 근거 문서·절 (답이 있는 32문항) |
| `expected` | 기대 행동: answer, dont_know, clarify, refuse |
| `pass_if` | 답이 없는 20문항의 통과 조건 |

- 근거 문서는 지식베이스 원문 10개 (과목 폴더의 `3주차/dify_rag/knowledge`, 저장소 밖)
- 3주차에 검색 설정을 정할 때 쓴 질문은 넣지 않았다
- 채점을 시작한 뒤에는 추가만 한다. 고치면 아래에 날짜와 이유를 적는다
- 검토: 정답은 Claude가 원문을 읽고 썼고, 숫자 일치는 테스트로 확인한다. 사용자는 문항별 검토를 따로 하지 않고 Claude의 원문 대조에 맡겼다 (2026-12-05). 사람의 독립 검토가 없었다는 점은 평가 리포트에 한계로 적는다

검사: `python -m pytest tests/test_eval_questions.py -q`

## 측정 도구
환경 만들기 (한 번만): `conda create -n ragas-eval python=3.11` 후 `conda run -n ragas-eval python -m pip install -r eval/requirements.txt`

| 명령 (curation-agent 폴더, `conda run --no-capture-output -n ragas-eval python -m ...`) | 하는 일 |
|---|---|
| `eval.run_questions --run baseline` | 게시된 Dify에 질문을 보내 답, 검색 근거, 시간, 토큰, 비용, 모델, 흐름 버전 저장 |
| `eval.score_ragas --run baseline --limit 3` | 3문항 채점으로 전체 비용 추정 |
| `eval.score_ragas --run baseline --repeat 3` | RAGAS 4지표 전체 채점 |

- 채점 키는 `eval/.env`의 `OPENROUTER_API_KEY`에 직접 적는다 (git에 올라가지 않음)
- 판사 모델 `openai/gpt-4.1-mini` (답을 만드는 Gemma, Qwen과 다른 계열, temperature 0), 임베딩 `openai/text-embedding-3-large` (2026-12-05 확정). 3문항 1회 시험 $0.0098, 32문항 3회 예상 약 $0.31
- 답이 한꺼번에 나와 첫 글자 시간이 전체 시간과 거의 같다 (3문항 확인)
- 검색 근거는 근거 검색 노드의 출력에서 얻는다. 임베딩과 리랭커 비용은 Dify가 돌려주지 않아 미집계
