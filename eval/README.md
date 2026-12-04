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
