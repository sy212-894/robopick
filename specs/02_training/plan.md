# 2단계: 계획

1. 규칙 커밋 (새 결과를 보기 전)
2. 파일럿 노트북 `kaggle/08_square_long_pilot.ipynb` (생성: `kaggle/build_square_long_notebook.py`)
3. Kaggle에서 파일럿 실행. 추정 GPU 2~3시간 (학습 2개 x 약 45분 + 시험 300회)
4. `python kaggle/pick_square_epoch.py <파일럿 결과>`로 학습 길이 E를 고른다
5. 본 실험 노트북 생성. 추정 GPU 약 12시간이라 Kaggle 한 번 실행 한도에 맞춰 둘로 나눈다
6. 판정은 `config.judge_epoch`(E)의 시험 결과로 낸다. 지금의 `train_eval.collect`는 가장 큰 epoch를 최종으로 보므로 E가 600보다 작을 때를 판정 전에 맞춘다. 근거표 반영은 6단계

## 2026-12-05 파일럿 첫 실행 실패와 수정
- Version #1은 대기열에서 취소, Version #2는 설치 단계(약 2분)에서 실패. 학습은 시작되지 않았고 결과도 없다
- 원인: 새 mujoco의 플러그인 파일이 남아 3.3.0이 로딩되지 않음 (`libmujoco.so.4.1.0` 없음), `egl_probe` 빌드 실패, `/kaggle/temp` 없음
- 수정: 설치 셀의 세 곳을 바꾸고, 긴 학습 전에 1 epoch(2 step) 학습과 시험 1회를 하는 사전 점검 셀(6b)을 넣었다
- 판정 규칙, 시범 목록, 학습 설정, 지문은 그대로다

## 2026-12-05 파일럿 결과: B1b 중단
| 묶음 (학습 시드 101) | 400 | 800 | 1200 | 1600 | 2000 epoch |
|---|---|---|---|---|---|
| train | 6/30 | 8/30 | 10/30 | 6/30 | 7/30 |
| random_150 | 1/30 | 7/30 | 5/30 | 9/30 | 7/30 |

- 결과 파일 `results_pilot_f6a0c6fb5a74469c.json`. 학습 시간은 묶음마다 약 43분 (2593초, 2542초)
- 규칙의 순서: train이 15/30 이상인 epoch 없음, 가장 높은 값 10/30도 12/30 미만. 그래서 B1b를 중단하고 B1(600 epoch)이 주 판정이다
- 2000 epoch까지 늘려도 train의 성공률은 오르지 않았다. 시험 30번, 시드 1개의 파일럿이라 선별 효과에 대해서는 아무 말도 하지 않는다
- 5, 6번 계획(B1b 본 실험 노트북, judge_epoch)은 하지 않는다. 다음은 B1 본 실험이다

## 2026-12-05 시험 길이 진단

- robomimic 등록값(Square MH 500 step)과 다른 400 step으로 시험해 온 것을 확인했다
- 파일럿 모델 10개를 최대 500 step으로 다시 시험한다 (kaggle/08_square_horizon_check.ipynb, GPU 예상 약 1.5시간)
- 규칙과 B1의 시험 길이(500 step)는 결과를 보기 전에 judgement_rules.md에 적었다
- 2026-12-05: Kaggle 백그라운드 실행이 계속 대기해 취소했다. 진단 결과는 아직 없다

## 2026-12-05 B1, B2 실행 계획
1. 규칙 보충을 커밋 (결과 전)
2. `kaggle/build_stage2_notebooks.py`: B1 노트북 3개(`10_b1_square_s1~s3`), B2 파일럿(`11_b2_lift_pilot`)
3. `analysis/judge_stage2.py`: B2 파일럿의 epoch 선택, B1·B2 판정
4. Kaggle 실행. 추정 GPU: B1 노트북 하나에 약 2시간(모두 약 6시간), B2 파일럿 1시간 이내
5. B2 파일럿 결과로 epoch를 정해 본 실험 노트북(`11_b2_lift_main_s1~s3`)을 만들고 실행 (추정 2~4시간)
6. 판정, 순서표와 문서 갱신. 근거표 반영은 6단계

## 2026-12-05 B2 파일럿 결과: E = 160
원본: [lift_mh_96f5f8f986254f09_b2_pilot_kaggle.json](../../results/lift_mh_96f5f8f986254f09_b2_pilot_kaggle.json). 학습 시드 1개, epoch마다 시험 20번.

| epoch | 40 | 80 | 120 | 160 | 200 |
|---|---|---|---|---|---|
| train | 0/20 | 0/20 | 2/20 | 13/20 | 20/20 |
| random_150 | 0/20 | 0/20 | 1/20 | 17/20 | 20/20 |

- 규칙(train이 처음 10/20 이상인 epoch)에 따라 `judge_stage2.py pick`이 160을 골랐다. 본 실험은 160 epoch, 노트북 `kaggle/11_b2_lift_main_s1~s3`
- 파일럿이므로 선별 효과에 대해서는 말하지 않는다
- 200 epoch에서는 둘 다 20/20이라, 160과 200 사이에서 성공률이 가파르게 변한다. 시드에 따라 160 epoch의 성공률이 크게 다를 수 있다

