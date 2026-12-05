---
type: concept
title: Square MH (robomimic 너트 끼우기 데이터)
aliases: [square_mh, Square, Square MH, 너트 데이터]
tags: [robopick, 데이터셋]
---

# Square MH — robomimic 너트를 기둥에 끼우기, 여러 사람 시범 300개

> 10주차 실습용 정리 페이지. 값은 링크한 실험 문서에서 옮겼다.

## 현재 결론
- **추천 근거 확인 안 됨.** 기본값 150개를 쓰되 이 개수가 좋다는 근거는 없다 (2026-12-06, [6단계 근거 반영: Square와 Lift 본 실험 판정](robopick/exp-26-evidence))
- 새 시험 위치의 재실험(B1): 선별 150개 110/300, 무작위 150개 97/300, 전체 127/300 (600 epoch, 시험 500 step, 시드 3). 선별 - 무작위 +4.3%p 구분 불가 (95% 구간 -3.3 ~ +12.0), 전체 - 선별 +5.7%p 구분 불가 (95% 구간 -2.1 ~ +13.5)
- 앞선 결과(2026-10-12, 시험 400 step, 50회)의 선별 - 무작위 +10.7%p는 재실험에서 확인되지 않았다. 시험 조건이 달라 합산하지 않고 추천에 쓰지 않는다 ([Square로 일반화](robopick/exp-06-square))
- 규칙 점검: 통과. 품질 점수와 숙련도의 순위 상관 -0.710. 학습 효과가 아니다 ([선별 규칙 점검](robopick/exp-20-rule-check))
- 데이터: 270개(train) / 30개(valid), train 평균 269프레임. Can보다 어려운 과제

## 관련
- 프로젝트: [RoboPick](robopick/robopick)
- 다른 데이터: [Can MH](robopick/can-mh), [Lift MH](robopick/lift-mh)

<!-- timeline -->

## Timeline

- **2026-10-12** | [Square로 일반화](robopick/exp-06-square) — Can과 같은 분석·선별·학습 흐름을 그대로 적용, 600 epoch 주 판정 +10.7%p 차이 있음
- **2026-10-13** | [결과의 한계 점검](robopick/exp-10-robustness) — 보조 근거로 두고 추가 실험 멈춤
- **2026-10-17** | [근거표와 추천 개수](robopick/exp-14-evidence) — 근거표에 추천 150개로 들어감
- **2026-10-17** | [선별 규칙 점검](robopick/exp-20-rule-check) — 규칙 점검 통과
- **2026-12-05** | [1단계 기준 잡기 결과](robopick/exp-23-baseline) — 선별 품질 150개: 숙련 선택률 0.560 (무작위 95% 지점 0.380), 미숙 제외율 0.800 (95% 지점 0.511), 판정 '무작위보다 숙련 시범을 더 고름'. 학습 효과가 아니다 (출처 results/selection_quality/square_mh.json)
- **2026-12-05** | [5단계 새 데이터 형식 결과](robopick/exp-25-formats) — 규칙 점검: 통과, 순위 상관 -0.710 (95% 구간 -0.772 ~ -0.642). 학습 효과가 아니다 (출처 results/rule_check_b6.json)
- **2026-12-06** | [6단계 근거 반영: Square와 Lift 본 실험 판정](robopick/exp-26-evidence) — B1 재실험 판정: 선별 150개 110/300, 무작위 150개 97/300, 전체 127/300 (600 epoch, 시험 500 step, 시드 3). 선별 - 무작위 +4.3%p 구분 불가 (95% 구간 -3.3 ~ +12.0), 전체 - 선별 +5.7%p 구분 불가 (95% 구간 -2.1 ~ +13.5) (출처 results/evidence.json)
