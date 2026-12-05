---
title: "6단계 근거 반영: Square와 Lift 본 실험 판정 (2026-12-06)"
type: analysis
date: 2026-12-06
source: curation-agent/docs/26_evidence.md
tags: [robopick, 실험]
---

# 6단계: 근거 반영 (완료, 2026-12-06 사용자 화면 확인)

범위는 [specs/06_evidence](../specs/06_evidence/requirements.md). 10주차에 만든 gbrain(`C:\gbrain\brain.pglite`)에 이어서 더했다 (2026-12-06).

## 결과
| 항목 | 바꾸기 전 | 바꾼 뒤 |
|---|---|---|
| 페이지 | 22 | 28 (실험 3, 데이터셋 3 추가) |
| 링크 | 136 (모두 mentions) | 220 (mentions 172, tests_dataset 29, uses_method 19) |
| 이력 줄 | 17 | 36 |
| `gbrain search "추천 개수"` 1위 | exp-14-evidence | 같음 |

- 관계는 [gbrain/links.json](../gbrain/links.json)의 48개만 넣었고, 8개 질의(데이터셋 6, 방법 2)가 표와 모두 일치했다
- 이력의 숫자는 [gbrain/build_history.py](../gbrain/build_history.py)가 결과 파일에서 읽는다 (`tests/test_gbrain_history.py`)
- LIBERO는 결과 파일이 없어 같은 표본을 다시 진단해 [results/libero_sample.json](../results/libero_sample.json)에 저장했다. LeRobot 결과 파일에는 시각이 없어 문서의 날짜를 썼다
- 6-1 때는 `supersedes` 관계를 넣지 않았다. 앞 실험의 주 판정을 바꾼 문서가 없었다. Square 재실험 뒤 `exp-26-evidence -> exp-06-square` 하나를 넣었다 (아래 6-3)
- 임베딩은 로컬 Ollama로 했고 `think`나 외부 API는 부르지 않았다
- Hermes에서 새 기록을 읽는 것은 확인하지 않았다

## 다시 하는 법
```
python gbrain/build_history.py --base <10주차 gbrain-import/robopick 폴더>
gbrain import gbrain/pages --no-embed
gbrain extract links --source db
python gbrain/apply_links.py
gbrain embed --stale --catch-up
```

## 되돌리기
- 설정만: `gbrain schema downgrade`
- 10주차 상태 전체: gbrain을 쓰는 프로그램을 끄고 `C:\curation-data\gbrain_backup\before_stage6_idle`의 `brain.pglite`와 `config.json`을 제자리에 되돌려 놓는다. 읽을 수 있는 사본은 같은 폴더의 `export/`

## 6-3 Square 반영 (2026-12-06)
B1 재실험 (600 epoch, 시험 500 step, 평가 seed 12395, 지문 `bc3dac60d9664ed1`, 결과 파일은 [results/stage2/b1](../results/stage2/b1))

| 묶음 | 시드 1 / 2 / 3 (/100) | 합 (/300) | 95% 구간 |
|---|---|---|---|
| 선별 150 | 37 / 35 / 38 | 110 (36.7%) | 31.4 ~ 42.3 |
| 무작위 150 | 22 / 43 / 32 | 97 (32.3%) | 27.3 ~ 37.8 |
| 전체 270 | 38 / 30 / 59 | 127 (42.3%) | 36.9 ~ 48.0 |

| 성공 기준 | 차이 | 95% 구간 | 시드별 | 판정 |
|---|---|---|---|---|
| 1. 선별 − 무작위 | +4.3%p | −3.3 ~ +12.0 | +15 / −8 / +6 | **구분 불가** |
| 2. 전체 − 선별 (하락) | +5.7%p | −2.1 ~ +13.5 | +1 / −5 / +21 | **구분 불가**, 하락 5%p 이내 확인 안 됨 |

- 근거표의 Square 150 행을 새 결과로 바꿨고, 앞선 결과(+10.7%p, 400 step, 50회)는 "이전 결과"로만 남긴다. 합산하지 않고 추천에 쓰지 않는다
- Square의 추천은 사라졌다: 기본값 150개를 쓰되 이 개수가 좋다는 근거는 없다고 안내한다
- 앞선 결과와 다른 이유는 가려낼 수 없다. 시험 위치, 시험 길이(400 → 500 step), 시험 횟수(50 → 100)가 함께 달라졌고, 시드에 따른 흔들림(전체 30 ~ 59/100)이 비교하려는 차이보다 크다
- gbrain: 새 페이지 `exp-26-evidence`, Square 페이지의 현재 결론을 새 판정으로 다시 씀, 관계 4개 추가(그중 `supersedes` 1개). 페이지 29, 링크 229, 이력 37, 관계 질의 9개 일치 (바꾸기 전 사본은 `C:ration-datagbrain_backupbefore_square_b1`)
- GPU: B1 약 5.1시간 (시드 2, 3은 Kaggle 로그의 마지막 시각 1.76, 1.69시간. 시드 1은 결과 파일의 학습+평가 합 1.62시간이라 준비 시간이 빠져 있다)

## 6-3 Lift 반영 (2026-12-06)
B2 본 실험 (160 epoch, epoch당 100 step, 시험 500 step, 평가 seed 12395, 지문 `cd5013d9453ba8ba`, 결과 파일은 [results/stage2/b2](../results/stage2/b2))

| 묶음 | 시드 1 / 2 / 3 (/100) | 합 (/300) | 95% 구간 |
|---|---|---|---|
| 선별 150 | 98 / 89 / 100 | 287 (95.7%) | 92.7 ~ 97.5 |
| 무작위 150 | 82 / 68 / 84 | 234 (78.0%) | 73.0 ~ 82.3 |
| 전체 270 | 78 / 18 / 66 | 162 (54.0%) | 48.4 ~ 59.6 |

| 성공 기준 | 차이 | 95% 구간 | 시드별 | 판정 |
|---|---|---|---|---|
| 1. 선별 − 무작위 | +17.7%p | +12.8 ~ +22.6 | +16 / +21 / +16 | **선별이 높음**, 목표 +5%p 충족 |
| 2. 전체 − 선별 (하락) | −41.7%p | −47.5 ~ −35.8 | −20 / −71 / −34 | **하락 5%p 이내 확인** (선별이 오히려 높음) |

- 근거표에 Lift 150 행을 새로 넣었고 추천 개수는 150이다 (규칙: 하락 기준이 확인된 가장 작은 개수)
- 천장 규칙(무작위 95% 이상)에는 해당하지 않는다
- 추천 이유와 결과 화면에 "학습 중간인 160 epoch 한 시점의 결과"라는 안내를 붙였다 (결과를 본 뒤의 추가, [plan.md](../specs/06_evidence/plan.md))
- **해석의 범위:** 160 epoch 한 시점의 결과다. epoch당 100 step이 고정이라 묶음 크기와 상관없이 같은 횟수만큼 갱신한다. 파일럿(시드 1)에서 200 epoch에는 무작위와 전체가 20/20, 확인 학습(시드 1, 200 epoch)에서는 선별 150이 29/30, 전체가 30/30이었다. 따라서 "선별하면 더 적은 학습으로 성공률이 먼저 올라갔다"까지이며, 학습을 충분히 했을 때의 성능 차이는 말할 수 없다
- epoch 160은 파일럿에서 미리 정한 규칙(전체 데이터가 처음 10/20 이상)으로 골랐고, 본 실험 결과를 보고 바꾸지 않았다
- 전체 데이터의 시드 흔들림이 크다(18 ~ 78/100). 파일럿에서 본 것처럼 160 epoch는 성공률이 가파르게 변하는 구간이다
- 시드 2, 3의 실행은 02:03, 02:08(KST)에 시작됐고, 결과의 지문·설정·평가 seed가 시드 1과 같은 것을 확인했다
- gbrain: Lift 페이지의 현재 결론을 새 판정으로 다시 쓰고 관계 1개를 더했다. 이력 38, 관계 질의 9개 일치 (바꾸기 전 사본은 `C:\curation-data\gbrain_backup\before_lift_b2`)
- B2 본 실험 약 2.1시간 (시드 2, 3은 Kaggle 로그의 마지막 시각 47.4, 40.7분. 시드 1은 학습+평가 합 37분이라 준비 시간이 빠져 있다). 파일럿 시간은 포함하지 않았다

## 남은 것
- 6단계의 남은 항목은 없다 (6-3은 2026-12-06 사용자 화면 확인)
- 화면 확인 뒤의 수정: Lift에만 있던 "직접 확인하기"를 Can, Square 화면에도 똑같이 넣었다
- 6-3 준비 (2026-12-06, 남은 결과를 보기 전): 반영 규칙을 [judgement_rules.md](../specs/01_baseline/judgement_rules.md)에 적고 코드를 넣었다 (`tests/test_evidence_stage2.py`). 지금 근거표의 행은 바뀌지 않는다
- 달라지는 문장: 하락 기준만으로 추천하는 Can 135는 추천 이유에 "무작위로 고른 것보다 낫다고는 확인되지 않음"이 붙는다

## 관련 페이지

- 프로젝트: [RoboPick](robopick/robopick)
- [Square MH](robopick/square-mh)
- [Lift MH](robopick/lift-mh)
- [선별 방식](robopick/selection-method)
- [판정·근거표 규칙](robopick/evidence-rule)
- 판정을 바꾼 앞 실험: [Square로 일반화](robopick/exp-06-square)
