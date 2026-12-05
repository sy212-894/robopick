# 지원하지 않는 입력의 지금 동작 (C2 수정 전)

실행: `python -m analysis.unsupported_inputs`. 시험 파일은 Lift MH 앞 20개 시범을 바꿔 만들었다.

| 번호 | 입력 | 업로드 | 분석 | 선별 |
|---|---|---|---|---|
| U1 | Panda가 아닌 로봇 | 받음 | 통과 | 통과 (선별 10개) |
| U2 | 이미지만 있고 상태 값이 없음 | 받음 | KeyError: "Unable to synchronously open object (object 'object' doesn't exist)" | - |
| U3a | actions가 없음 | 받음 | KeyError: "Unable to synchronously open object (object 'actions' doesn't exist)" | - |
| U3b | env_args가 없음 | 받음 | KeyError: "Unable to synchronously open attribute (can't locate attribute: 'env_args')" | - |
| U3c | num_samples가 없음 | 받음 | KeyError: "Unable to synchronously open attribute (can't locate attribute: 'num_samples')" | - |
| U4 | 행동이 14차원 (두 팔) | 받음 | 통과 | 통과 (선별 10개) |
| U5a | HDF5가 아닌 내용 (csv를 .hdf5로) | 거절: HDF5 파일이 아닙니다 | - | - |
| U5b | data 그룹이 없는 HDF5 | 거절: robomimic 형식이 아닙니다 (data 그룹에 시범이 없음) | - | - |
| U5c | zip 파일 | 거절: 파일 이름은 영문·숫자·_.- 로 된 .hdf5만 받습니다 | - | - |

## 읽는 법
- **막히지 않는 것 2종 (가장 큰 문제)**: U1(다른 로봇)과 U4(행동 14차원)는 오류 없이 선별까지 된다. 지원하지 않는 데이터에 선별 결과가 나온다
- U2, U3은 분석에서 멈추지만 사용자에게 보일 안내가 아니라 파이썬 오류 문장(KeyError)이다. 대안 안내가 없다
- U5 세 가지는 업로드에서 이유와 함께 거절된다. 다만 지원 형식 안내는 없다
- 고치는 것은 4단계의 접수 점검(`check_input`, C2)이다
- Dify 대화를 거치지 않고 업로드 API와 도구 함수를 직접 불렀다. LLM이 오류를 어떻게 말로 옮기는지는 재지 않았다
- 시험 파일이 20개 시범이라 숙련도별 평균 일부가 비어 계산 경고가 났다. 판정에는 쓰지 않는 값이다
