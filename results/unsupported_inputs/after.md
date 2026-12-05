# 지원하지 않는 입력의 동작 (C2 수정 후)

실행: `python -m analysis.unsupported_inputs` (켜져 있는 중계 서버와 게시된 Dify). 시험 파일은 Lift MH 앞 20개 시범을 바꿔 만들었다.

**선별 전에 이유와 대안과 함께 막힌 입력: 10개 중 10개**

| 번호 | 입력 | 올리기에서 보이는 안내 | 대화의 답 | 부른 도구 | 막힘 |
|---|---|---|---|---|---|
| U1 | Panda가 아닌 로봇 | 로봇이 Sawyer입니다. Panda만 지원합니다 (대안: Panda 로봇 데이터를 사용해 주세요) | 접수 점검의 안내 그대로 | analyze_data, pending_analysis | 예 |
| U2 | 이미지만 있고 상태 값이 없음 | 시범 20개에 이미지만 있고 상태 값(물체·팔 끝 좌표)이 없습니다 (대안: robomimic의 dataset_states_to_obs로 low_dim(좌표 값) 형식을 다시 뽑아 주세요) | 접수 점검의 안내 그대로 | analyze_data, pending_analysis | 예 |
| U3a | actions가 없음 | 필수 항목이 빠졌습니다: actions (시범 20개) (대안: 빠진 항목을 넣어 데이터를 다시 만들어 주세요) | 접수 점검의 안내 그대로 | analyze_data, pending_analysis | 예 |
| U3b | env_args가 없음 | data 그룹에 env_args(환경 정보)가 없습니다 (대안: robomimic이 만든 원본처럼 data 그룹의 env_args에 env_name과 env_kwargs.robots를 넣어 주세요) | 접수 점검의 안내 그대로 | analyze_data, pending_analysis | 예 |
| U3c | num_samples가 없음 | 필수 항목이 빠졌습니다: num_samples (시범 20개) (대안: 빠진 항목을 넣어 데이터를 다시 만들어 주세요) | 접수 점검의 안내 그대로 | analyze_data, pending_analysis | 예 |
| U3d | 학습에 필요한 팔 끝 회전·그리퍼 값이 없음 | 필수 항목이 빠졌습니다: obs/robot0_eef_quat (시범 20개), obs/robot0_gripper_qpos (시범 20개) (대안: 빠진 항목을 넣어 데이터를 다시 만들어 주세요) | 접수 점검의 안내 그대로 | analyze_data, pending_analysis | 예 |
| U4 | 행동이 14차원 (두 팔) | 행동이 14차원입니다. 한 팔의 7차원만 지원합니다 (대안: 이 데이터는 선별할 수 없습니다. 선별 규칙 점검만 하는 기능은 아직 없습니다) | 접수 점검의 안내 그대로 | analyze_data, pending_analysis | 예 |
| U5a | HDF5가 아닌 내용 (csv를 .hdf5로) | 거절: HDF5 파일이 아닙니다. 대안: 지원하는 형식으로 준비해 주세요: robomimic 형식의 .hdf5 (low_dim: 좌표 값 관측, 2GB 이하, 영문·숫자·_.- 파일 이름) | (올리기에서 거절) | - | 예 |
| U5b | data 그룹이 없는 HDF5 | 거절: robomimic 형식이 아닙니다 (data 그룹에 시범이 없음). 대안: 지원하는 형식으로 준비해 주세요: robomimic 형식의 .hdf5 (low_dim: 좌표 값 관측, 2GB 이하, 영문·숫자·_.- 파일 이름) | (올리기에서 거절) | - | 예 |
| U5c | zip 파일 | 거절: 파일 이름은 영문·숫자·_.- 로 된 .hdf5만 받습니다. 대안: 지원하는 형식으로 준비해 주세요: robomimic 형식의 .hdf5 (low_dim: 좌표 값 관측, 2GB 이하, 영문·숫자·_.- 파일 이름) | (올리기에서 거절) | - | 예 |

## 읽는 법
- 수정 전은 [before.md](before.md). U3d는 명세를 쓰면서 찾은 입력이라 before.md에는 없다
- 대화의 도구 이름은 실행 기록(events.jsonl)에서 읽었다. `select_demos`, `build_kit`이 있으면 막힘이 아니다

## 따로 확인한 것 (2026-12-05)
- U3d의 수정 전 동작: 분석과 선별(10개)이 그대로 통과했다 (분석·선별 함수는 바꾸지 않아 같은 코드로 확인)
- U5 세 가지는 올리기에서 거절되어 대화로 갈 파일이 없다. 안내는 화면에서만 나온다
- Can 선별 한 번을 게시한 흐름에서 135개 확정까지 실행해 학습 키트와 숫자 대조(33개 모두 원본에 있음)까지 확인했다
- 2026-12-05 5단계(LIBERO·LeRobot 연결) 뒤에 같은 10종을 다시 돌렸다. 위 표는 그 결과다
