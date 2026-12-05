---
type: concept
title: Lift MH (robomimic 큐브 들기 데이터)
aliases: [lift_mh, Lift, Lift MH, 큐브 데이터]
tags: [robopick, 데이터셋]
---

# Lift MH — robomimic 큐브 들기, 여러 사람 시범 300개

> 10주차 실습용 정리 페이지. 값은 링크한 실험 문서에서 옮겼다.

## 현재 결론
- **근거 없음.** 학습 실험을 하지 않아 근거표에 없다. 추천 개수 없이 기본값 150개를 쓰고 "근거 없음"을 알린다 ([다른 데이터와 사용자 파일](robopick/exp-19-other-data), [판정·근거표 규칙](robopick/evidence-rule) 3번)
- "근거 없음"의 뜻: 이렇게 고르면 학습이 나아지는지가 이 데이터로 확인되지 않았다는 것. 고르는 규칙 자체는 다른 데이터와 같다 ([선별 방식](robopick/selection-method))
- 진단: 위치는 고르게 퍼져 부족한 칸 없음. 거의 같은 시범(2cm 미만) **632쌍**, 가장 가까운 쌍 0.8cm. 쉬운 작업이라 시범끼리 매우 비슷하다 ([다른 데이터와 사용자 파일](robopick/exp-19-other-data))
- 중복은 보고만 하고 빼지 않는다. 중복을 빼면 Lift 학습이 나아지는지는 실험하지 않았다
- 규칙 점검: 통과. 품질 점수와 숙련도의 순위 상관 -0.709 ([선별 규칙 점검](robopick/exp-20-rule-check)). 규칙 점검 통과가 학습 효과를 뜻하지는 않는다
- 사용자가 직접 확인하려면 비교 학습 노트북(선별·무작위·전체)을 돌리고 결과를 올리면 된다 ([학습 키트와 결과 판정](robopick/exp-16-kit-judge))
- 2026-12-05 추가: 빠른 확인 1회(시드 1)를 돌렸고 묶음끼리 구분할 수 없었다. 학습 효과 근거는 여전히 없다. 본 실험(B2)은 진행 중이다 ([4단계 접수와 사용자 제어 결과](robopick/exp-24-intake))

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
