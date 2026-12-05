---
type: concept
title: LIBERO 서랍 닫기 (진단만 하는 형식)
aliases: [LIBERO, libero]
tags: [robopick, 데이터셋]
---

# LIBERO 서랍 닫기 (진단만 하는 형식)

> 값은 저장소의 결과 파일에서 옮겼다.

## 현재 결론
- **진단과 참고 순서까지.** 추천 개수와 학습 키트를 만들지 않는다
- 참고 순서는 이 데이터에서 검증하지 않았다 (숙련도 라벨과 학습 실험이 없다)
- 표본 한 작업(50개)만 확인했다. 다른 LIBERO 작업까지 같다고 말할 수 없다

## 관련
- 프로젝트: [RoboPick](robopick/robopick)

<!-- timeline -->

## Timeline

- **2026-12-05** | [5단계 새 데이터 형식 결과](robopick/exp-25-formats) — 진단: 시범 50개, 길이 58~110, 거의 같은 시범 12쌍 (문턱값은 Can 기준). 참고 순서는 검증하지 않았다 (출처 results/libero_sample.json)
