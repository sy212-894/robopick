---
type: concept
title: Can MH (robomimic 캔 옮기기 데이터)
aliases: [can_mh, Can, Can MH, 캔 데이터]
tags: [robopick, 데이터셋]
---

# Can MH — robomimic 캔 옮기기, 여러 사람 시범 300개

> 10주차 실습용 정리 페이지. 위쪽은 지금 결론, 맨 아래 타임라인은 결론이 바뀌어 온 이력이다. 값은 링크한 실험 문서에서 옮겼다.

## 현재 결론
- **근거 있음. 추천 개수 135개.** [판정·근거표 규칙](robopick/evidence-rule) 1번(전체 대비 하락 5%p 이내가 확인된 개수 중 가장 작은 개수)을 따른 결과다 ([근거표와 추천 개수](robopick/exp-14-evidence))
- 개수별 주 판정 (선별 - 무작위, 같은 시험 위치끼리 짝지은 비교)
  - 60개: +21.0%p 차이 있음. 전체 대비 하락 5%p 이내는 확인 안 됨 ([예산 60 기준선 비교](robopick/exp-12-budget60))
  - 135개: +5.3%p 구분 불가(시드 3 반대). 전체 대비 하락 5%p 이내는 확인됨 ([예산 135개 실험](robopick/exp-09-budget135))
  - 150개: +13.7%p 구분 불가 ([Can 학습·평가](robopick/exp-05-train-evaluate)). 학습 시드를 5개로 늘린 추가 분석에서는 +20.0%p 차이 있음 ([학습 시드 4·5 추가](robopick/exp-11-seeds45))
- 진단: 캔 초기 위치가 가운데로 몰려 있고 부족한 칸 4개, 거의 같은 시범 0쌍 ([다른 데이터와 사용자 파일](robopick/exp-19-other-data))
- 규칙 점검: 통과. 품질 점수와 숙련도의 순위 상관 -0.647 ([선별 규칙 점검](robopick/exp-20-rule-check))
- 주의: 선별 효과의 크기는 학습 시드와 평가 난수에 크게 흔들린다. 시드 1개, 시험 50개만 보고 낸 "차이 있음"은 나중에 "구분 불가"로 바뀌었다 (아래 타임라인)
- 2026-12-05 추가: 라벨과 비교한 선별 품질에서 무작위보다 숙련 시범을 더 골랐다 (확인용, 학습 효과 아님) ([1단계 기준 잡기 결과](robopick/exp-23-baseline))

## 관련
- 프로젝트: [RoboPick](robopick/robopick)
- 같은 방법을 쓴 다른 데이터: [Square MH](robopick/square-mh), [Lift MH](robopick/lift-mh)
- 방법: [선별 방식](robopick/selection-method)

날짜는 각 실험 문서 제목에 적힌 날짜 기준.

<!-- timeline -->

## Timeline

- **2026-10-11** | [analyze_data 결과](robopick/exp-01-analyze-data) — 분석: train 270개, 캔 초기 위치 3x3 칸, 품질 신호 4개 선정
- **2026-10-11** | [select_demos 결과](robopick/exp-02-select-demos) — 150개 선별
- **2026-10-12** | [Can 학습·평가](robopick/exp-05-train-evaluate) — 처음(시드 1만): 선별 - 무작위 +14%p "차이 있음"
- **2026-10-12** | [Can 학습·평가](robopick/exp-05-train-evaluate) — 시드 3개로 늘리자 +8%p "구분 불가"로 줄어듦
- **2026-10-12** | [Can 학습·평가](robopick/exp-05-train-evaluate) — 짝지은 비교, 시험 50개: +24%p "차이 있음"
- **2026-10-12** | [Can 학습·평가](robopick/exp-05-train-evaluate) — 최종 평가, 시험 100개: +13.7%p "구분 불가"
- **2026-10-13** | [예산 135개 실험](robopick/exp-09-budget135) — 예산 135개: +5.3%p 구분 불가, 전체 대비 하락 5%p 이내 확인
- **2026-10-13** | [학습 시드 4·5 추가](robopick/exp-11-seeds45) — 시드 5개: +20.0%p 차이 있음 (근거표 표기 기준)
- **2026-10-13** | [예산 60 기준선 비교](robopick/exp-12-budget60) — 예산 60개: 무작위 대비 +21.0%p 차이 있음
- **2026-10-17** | [근거표와 추천 개수](robopick/exp-14-evidence) — 근거표 확정, 추천 135개
- **2026-10-17** | [선별 규칙 점검](robopick/exp-20-rule-check) — 규칙 점검 통과
- **2026-12-05** | [1단계 기준 잡기 결과](robopick/exp-23-baseline) — 선별 품질 60개: 숙련 선택률 0.650 (무작위 95% 지점 0.417), 미숙 제외율 0.956 (95% 지점 0.833), 판정 '무작위보다 숙련 시범을 더 고름'. 학습 효과가 아니다 (출처 results/selection_quality/can_mh.json)
- **2026-12-05** | [1단계 기준 잡기 결과](robopick/exp-23-baseline) — 선별 품질 135개: 숙련 선택률 0.570 (무작위 95% 지점 0.378), 미숙 제외율 0.867 (95% 지점 0.567), 판정 '무작위보다 숙련 시범을 더 고름'. 학습 효과가 아니다 (출처 results/selection_quality/can_mh.json)
- **2026-12-05** | [1단계 기준 잡기 결과](robopick/exp-23-baseline) — 선별 품질 150개: 숙련 선택률 0.540 (무작위 95% 지점 0.380), 미숙 제외율 0.833 (95% 지점 0.511), 판정 '무작위보다 숙련 시범을 더 고름'. 학습 효과가 아니다 (출처 results/selection_quality/can_mh.json)
- **2026-12-05** | [5단계 새 데이터 형식 결과](robopick/exp-25-formats) — 규칙 점검: 통과, 순위 상관 -0.647 (95% 구간 -0.712 ~ -0.569). 학습 효과가 아니다 (출처 results/rule_check_b6.json)
