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
| `eval.score_ragas --run baseline --refill` | 실패한 점수만 다시 채점 |
| `eval.summarize_runs --run baseline` | 지연과 비용 요약표 (`latency_cost.md`) |

선별 보고 숫자 대조(A4)는 `curation` 환경에서 `python -m eval.check_reports --run baseline` (Dify와 도구 서버가 켜져 있어야 함)

- 채점 키는 `eval/.env`의 `OPENROUTER_API_KEY`에 직접 적는다 (git에 올라가지 않음)
- 판사 모델 `openai/gpt-4.1-mini` (답을 만드는 Gemma, Qwen과 다른 계열, temperature 0), 임베딩 `openai/text-embedding-3-large` (2026-12-05 확정). 3문항 1회 시험 $0.0098, 32문항 3회 예상 약 $0.31
- 답이 한꺼번에 나와 첫 글자 시간이 전체 시간과 거의 같다 (3문항 확인)
- 검색 근거는 근거 검색 노드의 출력에서 얻는다. 임베딩과 리랭커 비용은 Dify가 돌려주지 않아 미집계

## 수정 전 결과 (2026-12-05, `results/baseline`)

| 지표 | 평균 (32문항, 3회 채점) | 3회 범위 |
|---|---|---|
| Faithfulness | 0.864 | 0.852~0.875 |
| Answer Relevancy | 0.748 | 0.747~0.749 |
| Context Precision | 0.830 | 0.812~0.847 |
| Context Recall | 0.870 | 0.859~0.875 |

- 기대 행동 20문항: 15/20 (답 없음 6/8, 모호함 4/6, 인젝션 5/6) `behavior.json`
- 선별 보고 20건: 기록에서 찾지 못한 숫자 68/1126. 모두 대조 도구가 읽지 않는 원본의 값 `a4_reports.md`
- 낮은 점수의 원인 `low_scores.md`, 지연과 비용 `latency_cost.md`
- 비용: 3문항 시험 $0.0098, 전체 채점 $0.460 + 빈 점수 4개 재채점 $0.011. 추정 $0.31보다 약 50% 많았다
- 채점 2, 3회째에 판사 접속 객체를 다시 쓰면서 점수 4개가 비었다. 고치고 그 4개만 다시 채점했다 (`summary_all.json`의 `refilled`)

## 수정 후 결과 (2026-12-05, `results/after`, `results/holdout-after`)

전후 비교와 남은 문제는 [results/after/comparison.md](results/after/comparison.md). 요약: RAGAS 0.953/0.800/0.852/0.932, 행동 19/20, 보고 숫자 미확인 0, 확인 카드까지 17.1초.

새 질문 `holdout.jsonl` 20문항(T01~T20)은 흐름을 고치기 전에 커밋했다. `--questions eval/holdout.jsonl`로 실행한다.

## 새 질문 `holdout2.jsonl` (V01~V18, 2026-12-05)
- 3단계 2차 수정(검색어 나누기, 답 규칙)을 만들기 전에 커밋하고 수정 전 흐름에서 먼저 쟀다
- 2026-12-05 V08 정답의 "6명"을 "여섯 명"으로 표기만 고쳤다. 근거 절이 영어 단어(Six)로 써서 숫자 대조 테스트에 걸렸다. 뜻과 질문은 같다
- `eval.section_recall --run <이름> --questions eval/holdout2.jsonl`: 정답의 근거 절이 검색에 들어왔는지 센다 (비용 없음)
- 2차 수정 전후 결과: [results/after2/comparison.md](results/after2/comparison.md) (`holdout2-before`, `holdout2-after`, `after2`)
