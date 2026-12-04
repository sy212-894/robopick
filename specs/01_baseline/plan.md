# 1단계 기준 잡기: 작업 순서

작업 묶음마다 브랜치 하나, PR 하나. 앞 묶음이 Merge된 뒤 다음으로 간다.

## 묶음 1. 규칙 커밋 (`docs/baseline-rules`)
1. `specs/`와 `docs/22_final_plan.md`를 커밋
2. 이 커밋 전에는 Transport 데이터의 라벨 결과를 열지 않는다

## 묶음 2. 질문셋 (`feat/eval-questions`)
1. 지식베이스 문서 10개를 읽고 52문항 초안 (`eval/questions.jsonl`)
2. 항목 수, 유형별 수, 근거 절이 실제로 있는지 검사하는 테스트
3. 사용자 검토 후 커밋

## 묶음 3. 측정 도구와 기록 (`feat/eval-runner`)
1. 게시된 Dify에서 답, 검색 근거, 노드별 시간, 토큰, 비용이 API로 나오는지 3문항으로 확인. 안 나오는 값은 어디서 얻을지 정한다
2. `eval/run_questions.py`: 질문을 보내고 답, 근거, 첫 글자 시간, 전체 시간, 토큰, 비용, 모델, 흐름 파일의 버전(커밋 번호)을 저장 (A6). 게시본과 저장소의 흐름 파일이 같은지 먼저 확인
3. 새 conda 환경 `ragas-eval`에 RAGAS 설치, `eval/score_ragas.py`
4. 판사 LLM 후보와 3문항 시험 비용으로 전체 비용 추정 -> **사용자 승인**

## 묶음 4. 수정 전 측정 (`exp/baseline-measure`)
1. 52문항 답 생성, 32문항 RAGAS 3번 채점, 20문항 기대 행동 O/X
2. 낮은 점수 문항을 열어 검색 문제인지 생성 문제인지 표시 (14주차 p18)
3. `eval/check_reports.py`: 선별 요청 20건 실행, 숫자 불일치 비율, 5건 직접 대조 (A4)
4. 지연과 비용 요약표, 가장 큰 병목 하나 표시 (고치는 것은 3단계)

## 묶음 5. 선별 품질과 입력 확인 (`exp/selection-quality-inputs`)
1. `analysis/selection_quality.py`: A5 지표, Can·Square·Lift
2. Transport MH 내려받기 (**사용자 승인**) 후 같은 스크립트로 한 번 실행
3. U1~U5 시험 파일 만들기 (Lift 파일 복사본에서 항목을 빼거나 바꿈), 지금 업로드와 분석에서 어떻게 되는지 표
4. LeRobot, LIBERO 표본 내려받기 (**사용자 승인**) 후 구조 확인

## 마무리
- validation.md 확인, `docs/23_baseline.md`에 결과 정리, roadmap 상태 갱신
- 배운 점을 반영해 2단계 명세 작성. 2단계(학습 시작)는 묶음 1만 끝나면 시작할 수 있어, 묶음 2~5와 나란히 갈 수 있다
