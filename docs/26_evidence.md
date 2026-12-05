# 6단계: 근거 반영 (진행 중: 6-1, 6-2 완료, 6-3 대기)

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
- `supersedes` 관계는 넣지 않았다. 앞 실험의 주 판정을 바꾼 문서가 없다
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

## 남은 것
- 6-3: B1 Square, B2 Lift의 시드 1~3 결과가 모두 모이면 판정을 근거표, 웹, 이력에 반영
- 6-3 준비 (2026-12-06, 남은 결과를 보기 전): 반영 규칙을 [judgement_rules.md](../specs/01_baseline/judgement_rules.md)에 적고 코드를 넣었다 (`tests/test_evidence_stage2.py`). 지금 근거표의 행은 바뀌지 않는다
- 결과가 모이면: 결과 파일 3개를 `results/stage2/b1/`(Lift는 `b2/`)에 넣고 `python -m curation_tools.evidence --build`. 그 뒤 웹의 Square 설명 페이지(숫자가 화면에 직접 적혀 있다)와 gbrain 이력을 고친다
- 달라지는 문장: 하락 기준만으로 추천하는 Can 135는 추천 이유에 "무작위로 고른 것보다 낫다고는 확인되지 않음"이 붙는다
