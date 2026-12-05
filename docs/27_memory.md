# 7단계: 실험 기억 (진행 중: 7-1 알림 설치, 실제 완료 알림 확인 대기)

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
- 사용자 확인: 실제 실행의 완료 또는 막힘 알림 수신, 칸반 카드 확인
- 7-2 근거 JSON
