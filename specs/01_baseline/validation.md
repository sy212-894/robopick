# 1단계 기준 잡기: 완료 체크리스트

전부 확인해야 1단계 완료. 확인할 때 근거(파일, 커밋 번호)를 옆에 적는다.

## 규칙
- [x] judgement_rules.md가 커밋됐고, 그 커밋 시각이 새 실험 결과 파일보다 앞선다 (c478310. Transport 라벨 읽기 규칙은 Transport 결과보다 먼저 커밋)

## 질문셋 (A1)
- [x] 50개 이상이고 유형별 수가 requirements와 같다 (52개, tests/test_eval_questions.py)
- [x] 답이 있는 문항은 참조 정답과 근거 절이 있고, 그 절이 문서에 실제로 있다 (같은 테스트)
- [x] 답 없음, 모호함, 인젝션 문항에 기대 행동이 적혀 있다 (eval/questions.jsonl)
- [x] 검토(사용자가 Claude의 원문 대조에 맡김, eval/README.md)를 거쳤고, 채점 전에 커밋됐다 (PR 40이 첫 채점보다 먼저)

## 측정 (A2, A6)
- [x] 4지표 점수와 3회 반복의 평균, 범위가 표로 있다 (eval/README.md, results/baseline/summary_all.json)
- [x] 기대 행동 20문항의 O/X 표가 있다 (results/baseline/behavior.json, 15/20, Claude 판정)
- [x] 판사 모델, 질문셋 커밋, 흐름 파일 커밋이 결과에 적혀 있다 (summary_all.json, meta.json)
- [x] 문항마다 첫 글자 시간, 전체 시간, 토큰, 비용, 모델이 저장됐다. 얻지 못한 값은 '미집계'로 적혀 있다 (answers.jsonl, latency_cost.md. 임베딩·리랭커 비용 미집계)
- [x] 실제 든 비용을 추정과 나란히 적었다 (eval/README.md: 추정 $0.31, 실제 약 $0.47)

## 숫자 불일치 (A4)
- [x] 보고 20건의 불일치 비율이 있다 (results/baseline/a4_reports.md)
- [x] 5건을 직접 대조한 결과와 검사 도구가 놓친 것이 적혀 있다 (a4_reports.md. 대조는 Claude가 했고 사람의 독립 대조는 없음)

## 선별 품질 (A5)
- [x] Can, Square, Lift, Transport의 두 지표와 무작위 비교가 규칙대로 판정됐다 (results/selection_quality)
- [x] 각 결과에 '이미 본 정도'가 함께 적혀 있다 (results/selection_quality/README.md)

## 입력과 형식
- [x] U1~U5 시험 파일이 있고, 지금 동작(어디서 무슨 메시지로 실패하거나 통과하는지)이 표로 있다 (results/unsupported_inputs/before.md)
- [x] LeRobot, LIBERO 각각에 대해 길이, 이동 경로, 멈춤, 그리퍼 전환, 초기 위치, 숙련도 라벨을 얻을 수 있는지 표가 있다 (docs/23_baseline.md)

## 공통
- [x] Dify 흐름과 `curation_tools`의 동작이 바뀌지 않았다 (기존 테스트 통과) (묶음 5에서는 바꾸지 않음. 묶음 4와 5 사이의 변경은 사용자 지시로 먼저 한 3단계 수정)
- [x] API 키가 저장소의 어떤 파일에도 없다 (git grep으로 확인)
- [x] roadmap 상태가 갱신됐다 (specs/roadmap.md, docs/22)
