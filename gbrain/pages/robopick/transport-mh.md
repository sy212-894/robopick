---
type: concept
title: Transport MH (robomimic 두 팔 옮기기 데이터)
aliases: [transport_mh, Transport, 두 팔 데이터]
tags: [robopick, 데이터셋]
---

# Transport MH (robomimic 두 팔 옮기기 데이터)

> 값은 저장소의 결과 파일에서 옮겼다.

## 현재 결론
- **지원하지 않음.** 접수에서 선별과 학습 키트를 막는다. 학습 실험이 없다
- 라벨과 비교한 규칙 점검과 선별 품질만 계산했다. 점수가 좋은 시범이 숙련자 시범이라는 데까지이며 학습 효과가 아니다
- 위치 칸의 기준값이 거의 변하지 않아 선별 품질 결과는 사실상 품질 점수의 효과다

## 관련
- 프로젝트: [RoboPick](robopick/robopick)

<!-- timeline -->

## Timeline

- **2026-12-05** | [1단계 기준 잡기 결과](robopick/exp-23-baseline) — 선별 품질 150개: 숙련 선택률 0.293 (무작위 95% 지점 0.200), 미숙 제외율 0.822 (95% 지점 0.556), 판정 '무작위보다 숙련 시범을 더 고름'. 학습 효과가 아니다 (출처 results/selection_quality/transport_mh.json)
- **2026-12-05** | [5단계 새 데이터 형식 결과](robopick/exp-25-formats) — 규칙 점검 (두 팔, 주 계산): 통과, 순위 상관 -0.702 (95% 구간 -0.769 ~ -0.624). 학습 효과가 아니다 (출처 results/rule_check_b6.json)
- **2026-12-05** | [5단계 새 데이터 형식 결과](robopick/exp-25-formats) — 규칙 점검 (첫 번째 팔만, 보조): 통과, 순위 상관 -0.722 (95% 구간 -0.781 ~ -0.653). 학습 효과가 아니다 (출처 results/rule_check_b6.json)
