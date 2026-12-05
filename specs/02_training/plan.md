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
