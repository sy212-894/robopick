---
title: "1단계 기준 잡기 결과 (2026-12-05)"
type: analysis
date: 2026-12-05
source: curation-agent/docs/23_baseline.md
tags: [robopick, 실험]
---

# 1단계 기준 잡기 결과 (2026-12-05)

- A2, A4, A6 수정 전: [eval/README.md](../eval/README.md)
- A5 선별 품질: [results/selection_quality](../results/selection_quality/README.md) (처음 보는 Transport 포함, 6개 모두 '무작위보다 숙련 시범을 더 고름')
- 지원하지 않는 입력의 수정 전 동작: [results/unsupported_inputs/before.md](../results/unsupported_inputs/before.md)
- B4, B5 파일 구조: 아래

## 내려받은 표본

크기와 SHA256(파일 내용의 지문)을 Hugging Face 목록과 대조했다. 저장 위치 `C:/curation-data/raw` (저장소 밖).

| 용도 | 저장소 | 파일 | 크기 |
|---|---|---|---|
| A5 Transport | robomimic/robomimic_datasets | v1.5/transport/mh/low_dim_v15.hdf5 | 621 MB |
| B5 LIBERO | yifengzhu-hf/LIBERO-datasets | libero_90/KITCHEN_SCENE5_close_the_top_drawer_of_the_cabinet_demo.hdf5 | 377 MB |
| B4 LeRobot | lerobot/svla_so101_pickplace (apache-2.0) | 설명 파일, meta 4개, data parquet 1개 (영상 제외) | 약 0.5 MB |

## B4, B5 파일 구조

각 형식에서 표본 하나씩만 봤다. 다른 데이터까지 같다고 말할 수 없다.

| | LIBERO 표본 (서랍 닫기) | LeRobot 표본 (SO101 집어 넣기) |
|---|---|---|
| 형식 | HDF5, `data/demo_N` 50개 | parquet(표 형식 파일) + 영상, v3.0, 50 에피소드 11,939 프레임, 30fps |
| 로봇 | Panda | so100_follower |
| 행동 | 7차원 | 6차원 관절 목표 (그리퍼 포함) |
| 상태 | `obs/ee_pos`, `gripper_states`, `joint_states`, `states`(64차원), 카메라 2개 | `observation.state` 6차원 관절, 카메라 2개 |

| 우리가 쓰는 값 | LIBERO | LeRobot |
|---|---|---|
| 길이 | 가능 (58~110) | 가능 (에피소드 `length`) |
| 이동 경로 길이 | 가능 (`obs/ee_pos`, 키 이름만 다름) | **그대로는 불가**. 손끝 위치가 없다. 관절 공간 거리로 바꾸거나 로봇 모델로 계산해야 한다 |
| 멈춤 비율 | 가능 (같은 키) | 관절 값으로 가능하나 문턱값을 새로 정해야 한다 |
| 그리퍼 전환 수 | 계산은 되나 이 표본은 50개 모두 0 (행동의 그리퍼 값이 -1로 고정) | `gripper.pos`가 연속 값이라 문턱값이 필요 |
| 물체 초기 위치 | `states` 안에 있으나 위치를 직접 알려 주는 키가 없다. `model_file`의 물체 관절 이름으로 칸을 찾아야 한다 | **없음** (영상에만 있다) |
| 숙련도 라벨 | 없음 | 없음 |
| train/valid 분할 | 없음 | train만 (`0:50`) |

5단계에 넘기는 것
- LIBERO: 키 이름 바꾸기와 물체 위치 읽기. 숙련도 라벨이 없어 선별 품질은 '점검 불가'
- LeRobot SO101: 위치 칸 배분과 손끝 경로를 쓸 수 없다. 시뮬레이터 평가도 없어, 5단계의 완료 기준("진단부터 학습 키트까지")을 시작하기 전에 어디까지 지원할지 다시 정해야 한다
- README의 설명은 v2.1인데 `meta/info.json`은 v3.0이다. 파일을 기준으로 한다
- Transport: 위치 칸의 기준이 되는 값이 작업마다 다르다. 물체 위치를 고정 번호로 읽는 지금 방식은 다른 작업에서 틀릴 수 있다 (B6, C2)

## 관련 페이지

- 프로젝트: [RoboPick](robopick/robopick)
- [Can MH](robopick/can-mh)
- [Square MH](robopick/square-mh)
- [Lift MH](robopick/lift-mh)
- [Transport MH](robopick/transport-mh)
- [선별 방식](robopick/selection-method)
