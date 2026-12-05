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

## 추가 2026-12-06: Lift 행에 읽는 범위를 붙인다 (B2 결과를 본 뒤)
- 어떤 결과를 본 뒤인지: B2 시드 1~3의 판정(선별이 높음, 하락 5%p 이내 확인)
- 이유: 160 epoch는 성공률이 가파르게 변하는 구간이고, 200 epoch의 파일럿과 확인 학습(시드 1)에서는 차이가 보이지 않았다. 추천 150개만 보여 주면 사용자가 더 길게 학습해도 같은 차이가 난다고 읽을 수 있다
- 바꾸는 것: Lift의 B2 행에 안내 문장 하나. 판정, 행의 숫자, 추천 규칙은 바꾸지 않는다. 판정 규칙 파일(judgement_rules.md)은 고치지 않는다
