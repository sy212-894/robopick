# 1단계 기준 잡기 결과 (작성 중)

- A2, A4, A6 수정 전: [eval/README.md](../eval/README.md)
- A5 선별 품질: [results/selection_quality](../results/selection_quality/README.md) (Transport 남음)
- 지원하지 않는 입력의 수정 전 동작: [results/unsupported_inputs/before.md](../results/unsupported_inputs/before.md)
- B4, B5 파일 구조: 표본을 내려받은 뒤 여기에 적는다

## 내려받을 표본 (승인 대기)

크기는 Hugging Face 목록에서 2026-12-05에 읽었다. 아직 내려받지 않았다.

| 용도 | 저장소 | 파일 | 크기 |
|---|---|---|---|
| A5 처음 보는 데이터 시험 | robomimic/robomimic_datasets | v1.5/transport/mh/low_dim_v15.hdf5 | 621 MB |
| B5 LIBERO 구조 확인 | yifengzhu-hf/LIBERO-datasets | libero_90/KITCHEN_SCENE5_close_the_top_drawer_of_the_cabinet_demo.hdf5 (목록에서 가장 작은 것) | 377 MB |
| B4 LeRobot 구조 확인 | lerobot/svla_so101_pickplace | README.md, meta/ 4개 파일, data/chunk-000/file-000.parquet (영상 제외) | 약 0.5 MB |

저장 위치: `C:/curation-data/raw` (저장소 밖)
