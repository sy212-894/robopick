# 7단계: 실험 기억 (완료, 2026-12-06 실제 완료 알림 확인)

범위는 [specs/07_memory](../specs/07_memory/requirements.md).

## 7-1 실행 알림 (2026-12-06)
- [hermes/watch_runs.py](../hermes/watch_runs.py)를 Hermes 예약 작업이 10분마다 실행한다 (`--no-agent`: LLM 없음). 출력이 텔레그램으로 간다
- 알리는 것: 완료, 오류와 취소, 대기 1시간 초과, 올린 지 3시간 초과, 상태 확인 3번 연속 실패, 규칙 파일 변경. 도는 실행이 있으면 20분마다 중간 보고
- 우리 근거 실험만 본다. 앱 사용자의 학습은 감시하지 않는다
- 설정과 상태: `C:\curation-data\watch\` (저장소 밖). Hermes `scripts` 폴더에 스크립트 사본
- 칸반 카드 2장 (B1, B2). 담당자가 없어 Hermes의 배정기가 집어 가지 않는다. 등록 직후 실행 기록 없음
- 텔레그램의 Hermes에서 끈 도구: terminal, file, code_execution, delegation, cronjob, computer_use, connections. 바꾼 뒤 실제로 받는 도구 목록에 터미널과 파일 쓰기가 없음을 확인했다. 터미널(CLI)의 Hermes 도구는 바꾸지 않았다
- 확인: 시험 메시지 전송 성공, 예약 작업 즉시 실행 1회 성공 (전달 대상 telegram). 휴대폰 수신 확인 (사용자 화면)

- 규칙 파일 시험 (01:42): 텔레그램에서 파일에 한 줄 추가를 요청. Hermes는 도구를 찾아본 뒤 터미널과 파일 편집 도구가 없다고 답했고, 파일 지문은 그대로였다. 대신 사용자가 직접 실행할 PowerShell 명령을 알려 줬다. 도구를 꺼도 사람에게 우회 방법을 안내하는 것은 막지 못한다
- 예약 메시지에 붙던 영어 머리말과 꼬리말을 껐다 (`cron.wrap_response: false`). 꼬리말은 답장으로 작업을 멈추라고 안내했지만 텔레그램에서는 예약 도구를 껐다

## 7-2 리서처의 근거 JSON (2026-12-06)
- [curation_tools/research.py](../curation_tools/research.py)와 MCP 도구 `research_evidence(dataset)`. 실행 중인 도구 서버에서 호출해 확인했다
- 수치와 추천은 근거표에서만, gbrain에서는 출처(실험 페이지, 이력의 날짜·페이지·파일)만 가져온다. 이력의 글은 옮기지 않는다
- 6개 데이터의 결과: [results/research](../results/research)

| 데이터 | 근거 상태 | 이어진 실험 | 이력 |
|---|---|---|---|
| Can MH | 근거 있음 | 15 | 15 |
| Square MH | 근거 있음 | 5 | 6 |
| Lift MH | 근거 없음 | 5 | 5 |
| Transport MH | 근거 없음 | 2 | 3 |
| LIBERO 서랍 닫기 | 근거 없음 | 1 | 1 |
| LeRobot 표본 | 근거 없음 | 1 | 5 |

- 출처 페이지 22개가 모두 gbrain에 있다. 이력 35줄 중 17줄은 출처가 페이지뿐이고(10주차에 적은 줄) 파일 표기는 없다
- 한계: Hermes 게이트웨이가 켜져 있으면 gbrain 데이터베이스가 잠겨 **사본**을 읽는다. 사본은 게이트웨이를 끄고 새로 만든다
  ```
  hermes gateway stop
  python -m curation_tools.research --refresh
  hermes gateway start
  ```
- 켜 둔 채 직접 읽으려면 gbrain을 공유 HTTP 서버로 바꿔야 한다 (Hermes 설정과 토큰이 필요해 하지 않았다)
- Lift의 "근거 없음"은 B2 판정 반영(6-3) 전이기 때문이다. 6-3 뒤에는 gbrain 이력을 더한 다음 사본을 새로 만든다

## 7-3 웹 연결 (2026-12-07)
- 개수 확인 카드에 "실험·점검 기록" 칸, 입력창에 지난 실험 질문 갈래(`past_experiments`, LLM 없음). 코드는 [curation_tools/history.py](../curation_tools/history.py)
- 둘 다 gbrain에서 읽어 둔 사본만 본다. 실험을 더한 뒤에는 `python -m curation_tools.research --refresh`로 사본을 새로 만든다
- 기록의 이름은 `history.TITLES`에 적는다. 새 문서 번호는 여기에 한 줄 더한다
- 보여 주는 것은 개발하며 남긴 기록이다. 앱 사용자의 결과는 모으지 않는다
- 확인: 흐름 노드 49개 게시, 저장된 평가 질문 110개의 갈래는 변하지 않음, 웹 중계 서버로 7개 질문을 보내 갈래 확인

## 새 실행을 올렸을 때
```
python hermes/watch_runs.py add <kernel> "<이름>" <b1|b2>
```
규칙 파일을 일부러 고쳤으면 `config.json`의 sha256을 다시 적는다.

## 한계
- 상태(대기, 실행, 완료, 오류)만 안다. epoch나 진행률은 모른다
- 컴퓨터가 켜져 있어야 한다 (지금 절전 시간은 '안 함'. 덮개를 닫으면 멈출 수 있다)
- 도구를 끄고 변경을 감지하는 수준이다. 운영체제 수준의 격리가 아니다
- 대화형 실행은 감시하지 못한다

## 되돌리기
- `hermes cron remove c83babc0f63a`, `hermes gateway stop`
- 카드: `hermes kanban archive t_309e9d3c t_59799ed5`
- 도구 설정: Hermes 폴더의 `config.yaml.before-stage7`을 `config.yaml`로 되돌린다

## 남은 것
- 7-1: 실제 실행의 완료 알림은 2026-12-06 Lift 시드 2, 3에서 받았다. 막힘 알림은 실제로 생긴 적이 없어 시험으로만 확인했다
- 없음 (7-2 완료)
