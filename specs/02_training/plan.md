# 2단계: 계획

1. 규칙 커밋 (새 결과를 보기 전)
2. 파일럿 노트북 `kaggle/08_square_long_pilot.ipynb` (생성: `kaggle/build_square_long_notebook.py`)
3. Kaggle에서 파일럿 실행. 추정 GPU 2~3시간 (학습 2개 x 약 45분 + 시험 300회)
4. `python kaggle/pick_square_epoch.py <파일럿 결과>`로 학습 길이 E를 고른다
5. 본 실험 노트북 생성. 추정 GPU 약 12시간이라 Kaggle 한 번 실행 한도에 맞춰 둘로 나눈다
6. 판정은 `config.judge_epoch`(E)의 시험 결과로 낸다. 지금의 `train_eval.collect`는 가장 큰 epoch를 최종으로 보므로 E가 600보다 작을 때를 판정 전에 맞춘다. 근거표 반영은 6단계
