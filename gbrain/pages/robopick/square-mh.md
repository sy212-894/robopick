---
type: concept
title: Square MH (robomimic 너트 끼우기 데이터)
aliases: [square_mh, Square, Square MH, 너트 데이터]
tags: [robopick, 데이터셋]
---

# Square MH — robomimic 너트를 기둥에 끼우기, 여러 사람 시범 300개

> 10주차 실습용 정리 페이지. 값은 링크한 실험 문서에서 옮겼다.

## 현재 결론
- **보조 근거. 추천 개수 150개.** 실험한 개수가 150개 하나이고, 전체 대비 하락 5%p 이내가 확인돼 [판정·근거표 규칙](robopick/evidence-rule) 1번에 해당한다 ([근거표와 추천 개수](robopick/exp-14-evidence))
- 주 판정(600 epoch 짝지은 비교): 선별 - 무작위 +10.7%p 차이 있음 (95% 구간 +0.5 ~ +20.8, 시드별 +12, +4, +16). 전체 - 선별 -8.7%p 구분 불가(선별이 더 높음, 하락 없음) ([Square로 일반화](robopick/exp-06-square))
- 확정의 정도는 약하다: 신뢰구간 아래 끝이 +0.5%p로 0에 가깝고, 성공률이 20%대로 낮으며, 400 epoch로 보거나 두 시점을 합치면 구분 불가가 된다 ([Square로 일반화](robopick/exp-06-square))
- 규칙 점검: 통과. 품질 점수와 숙련도의 순위 상관 -0.710 ([선별 규칙 점검](robopick/exp-20-rule-check))
- Square는 보조 근거로 두고 추가 실험은 멈추기로 했다(10/12 결정). 한계 보완은 로드맵 ([결과의 한계 점검](robopick/exp-10-robustness))
- 데이터: 270개(train) / 30개(valid), train 평균 269프레임. Can보다 어려운 과제
- 2026-12-05 추가: 새 시험 위치 100회, 학습 시드 3개의 Square 재실험(B1)을 시작했다. 시드가 모두 모이기 전에는 판정하지 않으며, 위의 결론은 그대로다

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
