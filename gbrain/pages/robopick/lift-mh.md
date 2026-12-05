---
type: concept
title: Lift MH (robomimic 큐브 들기 데이터)
aliases: [lift_mh, Lift, Lift MH, 큐브 데이터]
tags: [robopick, 데이터셋]
---

# Lift MH — robomimic 큐브 들기, 여러 사람 시범 300개

> 10주차 실습용 정리 페이지. 값은 링크한 실험 문서에서 옮겼다.

## 현재 결론
- **추천 개수 150개.** 단, 학습 중간인 160 epoch 한 시점의 결과다 (2026-12-06, [6단계 근거 반영: Square와 Lift 본 실험 판정](robopick/exp-26-evidence))
- 본 실험(B2): 선별 150개 287/300, 무작위 150개 234/300, 전체 162/300 (160 epoch, 시험 500 step, 시드 3). 선별 - 무작위 +17.7%p 차이 있음 (선별이 높음) (95% 구간 +12.8 ~ +22.6), 전체 - 선별 -41.7%p 하락 5%p 이내 확인 (95% 구간 -47.5 ~ -35.8)
- 더 길게 학습했을 때도 선별이 낫다는 근거는 아니다. 200 epoch의 파일럿과 확인 학습(시드 1)에서는 차이가 보이지 않았다 ([4단계 접수와 사용자 제어 결과](robopick/exp-24-intake))
- 데이터: 270개(train) / 30개(valid). Can, Square보다 쉬운 작업

## 관련
- 프로젝트: [RoboPick](robopick/robopick)
- 근거가 있는 데이터와 비교: [Can MH](robopick/can-mh), [Square MH](robopick/square-mh)

<!-- timeline -->

## Timeline

- **2026-10-17** | [다른 데이터와 사용자 파일](robopick/exp-19-other-data) — 분석·진단·선별·학습 키트가 Lift에서도 되는지 확인, 거의 같은 시범 632쌍
- **2026-10-17** | [선별 규칙 점검](robopick/exp-20-rule-check) — 규칙 점검 통과 (Lift 결과를 보기 전에 판정 규칙 커밋)
- **2026-12-05** | [1단계 기준 잡기 결과](robopick/exp-23-baseline) — 선별 품질 150개: 숙련 선택률 0.547 (무작위 95% 지점 0.380), 미숙 제외율 0.867 (95% 지점 0.511), 판정 '무작위보다 숙련 시범을 더 고름'. 학습 효과가 아니다 (출처 results/selection_quality/lift_mh.json)
- **2026-12-05** | [5단계 새 데이터 형식 결과](robopick/exp-25-formats) — 규칙 점검: 통과, 순위 상관 -0.709 (95% 구간 -0.757 ~ -0.648). 학습 효과가 아니다 (출처 results/rule_check_b6.json)
- **2026-12-05** | [4단계 접수와 사용자 제어 결과](robopick/exp-24-intake) — 빠른 확인 1회 (200 epoch, 시드 1, 시험 30번): 선별 60개 27/30, 선별 150개 29/30, 전체 30/30. 확인용이며 구분 불가, '근거 없음'은 그대로 (출처 results/lift_mh_0a5014514363053b_confirm_kaggle.json)
- **2026-12-06** | [6단계 근거 반영: Square와 Lift 본 실험 판정](robopick/exp-26-evidence) — B2 본 실험 판정: 선별 150개 287/300, 무작위 150개 234/300, 전체 162/300 (160 epoch, 시험 500 step, 시드 3). 선별 - 무작위 +17.7%p 차이 있음 (선별이 높음) (95% 구간 +12.8 ~ +22.6), 전체 - 선별 -41.7%p 하락 5%p 이내 확인 (95% 구간 -47.5 ~ -35.8) (출처 results/evidence.json)
