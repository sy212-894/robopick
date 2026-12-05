---
type: project
title: RoboPick (로봇 시범 데이터 선별 에이전트)
aliases: [RoboPick, robopick, 시범 선별 에이전트, curation-agent]
tags: [robopick, 실전AI에이전트, 8주차-MVP]
---

# RoboPick — 로봇 시범 데이터 선별 에이전트

> 10주차 실습용 정리 페이지. 내용은 아래에 링크한 실험 문서(원본: `curation-agent/docs`)에서 옮겼다.

## 현재 상태
- 실전 AI 에이전트 수업 8주차 MVP. 로봇 모방학습 데이터(robomimic)에서 중복·편중을 줄여 학습에 쓸 시범을 고르는 에이전트
- 우리는 학습을 돌리지 않는다. 선별 결과와 학습 키트를 주고, 사용자가 자기 환경에서 학습한 결과 파일을 올리면 판정한다 ([학습 키트와 결과 판정](robopick/exp-16-kit-judge))
- 핵심 줄기: 데이터 → 진단 → 개수 확인(사람) → 선별·검수 → 학습 키트 → (사용자 학습) → 결과 올리기 → 판정 ([실패 대비 점검](robopick/exp-21-failure-check))
- 사람이 끼어드는 곳은 두 군데: 고를 개수 확인, 학습 후 결과 올리기

## 데이터셋별 상태
- [Can MH](robopick/can-mh): 학습 실험 근거 있음, 추천 135개
- [Square MH](robopick/square-mh): 추천 근거 확인 안 됨 (2026-12-06 재실험에서 구분 불가)
- [Lift MH](robopick/lift-mh): 추천 150개 (2026-12-06 본 실험, 160 epoch 시점)
- [Transport MH](robopick/transport-mh): 지원하지 않음, 규칙 점검만
- [LIBERO 서랍 닫기](robopick/libero-drawer): 진단과 참고 순서까지
- [LeRobot 표본](robopick/lerobot-samples): 진단과 참고 순서까지

## 방법
- [선별 방식](robopick/selection-method): 품질 점수 4신호 + 위치 칸 배분, 데이터와 무관하게 같은 규칙
- [판정·근거표 규칙](robopick/evidence-rule): "차이 있음" 조건, 추천 개수 규칙, 결과 보기 전에 규칙 커밋

## 실험 문서 (시간 순)
1. [analyze_data 결과](robopick/exp-01-analyze-data) — 2026-10-11
2. [select_demos 결과](robopick/exp-02-select-demos) — 2026-10-11
3. [Can 학습·평가](robopick/exp-05-train-evaluate) — 2026-10-11 ~ 10-12
4. [Square로 일반화](robopick/exp-06-square) — 2026-10-12
5. [예산 135개 실험](robopick/exp-09-budget135) — 2026-10-13
6. [결과의 한계 점검](robopick/exp-10-robustness) — 2026-10-13
7. [학습 시드 4·5 추가](robopick/exp-11-seeds45) — 2026-10-13
8. [예산 60 기준선 비교](robopick/exp-12-budget60) — 2026-10-13
9. [근거표와 추천 개수](robopick/exp-14-evidence) — 2026-10-17
10. [학습 키트와 결과 판정](robopick/exp-16-kit-judge) — 2026-10-17
11. [다른 데이터와 사용자 파일](robopick/exp-19-other-data) — 2026-10-17
12. [선별 규칙 점검](robopick/exp-20-rule-check) — 2026-10-17
13. [핵심 줄기 실패 대비 점검](robopick/exp-21-failure-check) — 2026-10-17

<!-- timeline -->

## Timeline
- **2026-12-05** | [1단계 기준 잡기 결과](robopick/exp-23-baseline) — RAGAS (32문항, 1회): 충실도 0.915, 답변 관련성 0.814, 맥락 정밀도 0.856, 맥락 재현율 0.984. 3단계 2차 수정 뒤이며 충실도는 합격 기준 0.928에 미달 (출처 eval/results/after2/summary_all.json)
