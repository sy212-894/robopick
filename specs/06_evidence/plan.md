# 6단계: 계획 (2026-12-06 사용자 승인: 6-1, 6-2)

## 순서
1. 6-1 관계 유형
   - 뇌 파일 복사본 만들기, 지금 링크 수와 페이지 수 기록
   - `gbrain schema fork gbrain-base-v2 robopick` -> 유형 두 개 추가 -> `gbrain schema use robopick`
   - 관계 표 `gbrain/links.json`을 실험 문서를 읽고 작성 -> 커밋 -> 넣는 코드 실행
   - `gbrain graph-query`로 데이터셋별 결과를 표와 대조
2. 6-2 이력
   - `gbrain/build_history.py`: 결과 파일에서 이력 줄과 페이지를 만든다 (시험 포함)
   - `gbrain import`, 임베딩 갱신, `gbrain timeline`으로 확인
3. 6-3 판정 반영. 규칙: [judgement_rules.md](../01_baseline/judgement_rules.md)의 2026-12-06 추가
   - (결과 전, 완료) 반영 규칙 커밋, `curation_tools/evidence.py`와 결과 비교 화면 수정, 가짜 결과 시험
   - 결과 3개를 `results/stage2/b1/`(Lift는 `b2/`)에 모으고 `python -m curation_tools.evidence --build`
   - 웹의 Square 설명 페이지(`web/src/pages/Dataset.tsx`, 숫자가 직접 적혀 있음) 수정, 빌드, 서비스 재시작
   - gbrain의 Square, Lift 페이지 결론과 이력 추가
   - 사용자 화면 확인

## 예상 시간
- 6-1, 6-2: 1~2시간
- 6-3: 1~2시간 (학습 대기 시간 제외)

## 위험
- Hermes나 다른 프로그램이 gbrain을 쓰는 중이면 뇌 파일이 잠길 수 있다. 그때는 닫아 달라고 요청한다
- 팩을 바꾼 뒤 기존 검색이 달라지면 되돌리고 원인을 적는다
