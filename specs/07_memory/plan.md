# 7단계: 계획 (2026-12-06 사용자 승인: 7-1 시작)

## 순서
1. 7-1 알림 (D4). 학습이 도는 동안 확인해야 해서 먼저 한다
   - `hermes/watch_runs.py`: Kaggle 상태 조회, 알릴 일 판단, 이미 알린 것 기록. 감시 목록은 json 파일
   - 가짜 상태로 시험 (`tests/test_watch_runs.py`)
   - Hermes `scripts` 폴더에 복사, 게이트웨이 시작, 예약 작업 등록
   - 칸반에 Square, Lift 카드 등록. 에이전트가 자동으로 집어 가지 않는지 먼저 확인
   - 시험 알림 1번 (시험이라고 적힌 글), 이어서 B1 또는 B2 실제 실행의 완료 알림 확인
   - 텔레그램 쪽 터미널, 파일 쓰기 도구 끄기. 규칙 파일을 고쳐 달라고 요청해 파일이 그대로인지 확인
2. 7-2 근거 JSON (D2)
   - `curation_tools/research.py`와 MCP 도구, 시험
   - Can, Square, Lift, Transport, LIBERO로 실행해 `results/research/`에 저장
   - Hermes의 gbrain 연결이 켜진 상태에서도 읽히는지 확인 (PGLite는 동시에 한 프로그램만 쓸 수 있다)
3. 결과 문서 `docs/27_memory.md`, 순서표 상태 갱신

## 예상 시간 (추정)
- 7-1: 1~2시간, 7-2: 1~2시간
- 직접 할 일: 약 30분 (텔레그램에서 알림 확인, 규칙 파일 수정 요청 1번)
- 따로 기다리는 시간: Kaggle 실행이 끝날 때까지

## 바뀌는 것 (승인 필요)
| 대상 | 바꾸는 것 | 되돌리기 |
|---|---|---|
| Hermes | 게이트웨이 시작, 예약 작업 1개, 칸반 카드 2장, `scripts` 폴더에 파일 추가 | `hermes cron remove`, 카드 `hermes kanban archive`, `hermes gateway stop` |
| Hermes `config.yaml` | 텔레그램의 터미널, 파일 쓰기 도구 끄기 | 바꾸기 전 백업을 되돌림 |
| 저장소 | 새 코드와 문서 (브랜치 `feat/experiment-memory`) | 브랜치를 합치지 않음 |
