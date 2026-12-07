# RoboPick

로봇 모방학습용 시범(demonstration) 데이터를 학습 전에 진단하고, 좋은 시범만 골라 학습 키트로 만들어 주는 에이전트입니다. 고른 결과가 정말 나은지는 학습 결과 파일을 올리면 판정해 줍니다.

실전 AI 에이전트 시스템 설계·구축 개인 프로젝트. 8주차 MVP 위에 기말 계획([docs/22_final_plan.md](docs/22_final_plan.md))을 단계별로 더했습니다. 단계별 상태는 [specs/roadmap.md](specs/roadmap.md), 정리는 [docs/28_stage_summary.md](docs/28_stage_summary.md)에 있습니다.

![RoboPick 소개 화면](docs/images/web_home.png)

## 실험 결과 요약

robomimic Can (여러 사람이 모은 시범 300개, 학습 후보 270개) 기준입니다. 학습은 BC-RNN 400 epoch, 시험 100회이고, 같은 시험 위치끼리 짝지어 비교했습니다.

| 비교 | 결과 |
|---|---|
| 선별 135개 vs 전체 270개 | 87.7% vs 74.7%, 절반만 쓰고 더 높음 |
| 예산 60개에서 다른 고르는 방법 9가지와 비교 | 6가지는 시드 3개 모두 우리 방법이 높음, 3가지는 3개 중 2개 |
| 학습 키트 재현 (Kaggle T4) | 우리 실험과 시험 100번 중 100번 결과가 같음 |
| Square (더 어려운 작업, 600 epoch, 시험 500 step, 새 위치 100회 × 시드 3) | 선별 150개 36.7%, 무작위 150개 32.3%, 전체 42.3%. 선별 효과는 구분 불가(+4.3%p, 95% 구간 −3.3 ~ +12.0). 앞선 실험(400 step, 시험 50회)의 +10.7%p는 확인되지 않음 |
| Lift (쉬운 작업, 160 epoch, 시험 500 step, 새 위치 100회 × 시드 3) | 선별 150개 95.7%, 무작위 150개 78.0%, 전체 54.0%. 선별이 무작위보다 +17.7%p(95% 구간 +12.8 ~ +22.6). 학습 중간 시점의 결과이며, 200 epoch의 앞선 확인(시드 1개)에서는 차이가 보이지 않음 |

자세한 수치는 [docs/12_budget60.md](docs/12_budget60.md), [docs/06_square.md](docs/06_square.md), [docs/16_kit_judge.md](docs/16_kit_judge.md), [docs/26_evidence.md](docs/26_evidence.md)(Square 재실험, Lift 본 실험)에 있습니다. 답변 정확도 평가의 질문셋과 전후 비교는 [eval/](eval/)과 [평가 리포트](docs/29_eval_report.md)에 있습니다.

## 사용자 흐름

1. **데이터 정하기**: Can·Square 같은 공개 데이터를 고르거나 robomimic 형식(hdf5) 파일을 올립니다. 학습 목적만 말해도 맞는 데이터를 찾아 줍니다.
2. **접수 점검**: 지원 범위 밖의 파일(Panda가 아닌 로봇, 좌표 값 없음, 필수 항목 빠짐, 행동 7차원이 아님, robomimic 형식이 아님)은 선별 전에 막고 이유와 대안을 알려 줍니다.
3. **진단 보기**: 물체 위치가 몰린 곳, 거의 같은 시범, 선별 규칙이 이 데이터에도 맞는지 확인합니다.
4. **선별안 고르고 확정하기**: 개수별 선별안을 근거와 예상 학습 시간과 함께 두 표로 보여 줍니다. 품질 신호의 가중치를 바꿔 미리 볼 수 있고, 그 데이터로 남긴 지난 실험·점검 기록(gbrain)도 펼쳐 볼 수 있습니다. 사람이 확정해야만 선별과 키트가 만들어집니다.
5. **학습 키트 받기**: 선별한 데이터 파일, robomimic 설정, 노트북 4종(선별만 / 선별·무작위·전체 비교 / 빠른 시험 / 확인 학습)을 받습니다.
6. **결과 올리기**: 자기 환경(Colab, Kaggle, 리눅스 서버)에서 학습한 결과 파일을 올리면 판정 카드를 줍니다. 빠른 시험과 확인 학습의 결과는 판정하지 않고 확인용으로 표시합니다.

"Can으로 지난 실험 뭐 했어?"처럼 물으면 LLM을 거치지 않고 기록의 이름과 날짜로 답합니다. 이 기록은 개발하며 남긴 것이고, 앱 사용자의 결과는 모으지 않습니다.

실행 중에는 도구 사용 카드(입력, 결과, 걸린 시간)를 보여 주고, 중지를 누르면 새 선별과 키트를 막습니다.

### 지원 범위

| 구분 | 내용 |
|---|---|
| 됨 | Can MH, Square MH, Lift MH, Panda 로봇의 robomimic .hdf5 (low_dim, 행동 7차원, 2GB 이하) |
| 일부 됨 | 그 밖의 Panda 데이터: 진단·선별·키트까지, 추천 개수의 근거는 없음 |
| 진단만 | LIBERO .hdf5 (올리기, 데이터셋 화면), LeRobot v3 폴더 (데이터셋 화면). 추천 개수와 학습 키트 없음, 근거 없음 |
| 안 됨 | 다른 로봇, 두 팔·Transport·Tool Hang, 이미지만 있는 파일, LeRobot 올리기·rosbag·csv·zip |

## 처리 흐름

요청 하나가 Dify 채팅플로우(노드 49개)와 MCP 도구 서버를 거쳐 처리되는 순서입니다. 사람이 개입하는 곳은 Phase 2의 선별안 확인 한 곳입니다.

![처리 흐름도](docs/images/flow.png)

## 아키텍처

발표 시연은 노트북 한 대에서 실행합니다. 모델 호출은 OpenRouter로 나가고, 학습은 사용자가 자기 환경에서 합니다. 공개 시범 모드를 켜면 접속 코드와 횟수 제한이 있는 임시 주소로 밖에서도 접속할 수 있습니다.

![시스템 아키텍처](docs/images/architecture.png)

| 구성 요소 | 역할 | 위치 |
|---|---|---|
| 웹 화면 (`web/`) | React 19 · Vite · Tailwind. 소개 · 선별하기 · 데이터셋 · 실행 기록 | 빌드 결과를 중계 서버가 제공 |
| 중계 서버 (`webapi/`) | `/api` 요청을 Dify API로 전달, 스트림이 끊기면 다시 구독, 파일 업로드 저장 | `127.0.0.1:8900` |
| Dify 채팅플로우 (`dify/curation_chatflow.yml`) | 질문 해석, 근거 검색, 에이전트, 사람 승인, 실패 처리 | Docker (WSL2 리눅스 컨테이너) |
| MCP 도구 서버 (`curation_tools/`) | 진단 · 선별 · 검수 · 키트 · 판정 · 기록 | `127.0.0.1:8800/mcp` |
| 실험 기억 (`gbrain/`) | 지난 실험을 지식 문서와 연결 관계로 저장. 웹은 읽어 둔 사본을 사용 ([docs/27_memory.md](docs/27_memory.md)) | 로컬 |
| 멀티 에이전트 (`paperclip/`) | 직원 4명이 같은 MCP 도구를 쓰는 비교용 경로. 웹 화면과는 연결하지 않음 | 로컬 |
| 저장 공간 | 데이터, 실행 기록, 선별 결과, 키트, 올린 파일, gbrain 사본 | `C:\curation-data` (저장소에 포함하지 않음) |

### LLM

모두 OpenRouter API로 씁니다.

| 모델 | 쓰는 곳 |
|---|---|
| Gemma 4 26B | 에이전트, 질문 영어 변환, 최종 보고 |
| Qwen3.6 35B | 예비 에이전트 (Gemma가 실패하면 이어받음) |
| Qwen3 Reranker 8B | 근거 검색 결과 순서 재정렬 |
| text-embedding-3-large | 지식베이스 임베딩 |
| GLM-5.3 | Paperclip 검수자 (Paperclip의 다른 직원은 위의 두 모델) |
| GPT-4.1-mini | 평가할 때만, RAGAS 채점 |

## Dify 채팅플로우

<img width="4427" height="1110" alt="dify_workflow_light_small" src="https://github.com/user-attachments/assets/57ea476e-0fd3-4d52-a6c8-e2bc3937e493" />

- 노드 49개: LLM, 에이전트, 도구, 지식 검색, 분기, 코드, 사람 입력 노드로 구성 (위 캔버스 그림은 지난 실험 갈래를 더하기 전의 것)
- 학습 결과 질문과 지난 실험 질문은 에이전트를 거치지 않고 따로 처리합니다.
- 에이전트는 함수 호출 방식으로 `suggest_datasets`, `analyze_data`, `recommend_budget`을 골라 씁니다.
- 선별안 확인은 Dify의 사람 입력 노드로 멈춰서 기다립니다. 확정 / 취소 두 갈래입니다.
- 도구가 실패하면 그 단계의 안내 답변으로 끝납니다 (실패 갈래 10개). Dify는 MCP 도구 오류를 성공으로 처리하기 때문에, 검수 판정 노드에서 결과를 다시 확인합니다.

가져오는 방법과 노드별 설명은 [docs/17_dify_flow_v2.md](docs/17_dify_flow_v2.md)에 있습니다.

## MCP 도구

| 도구 | 하는 일 |
|---|---|
| `check_input` | 지원 범위인지 분석 전에 점검 (분석 도구도 같은 점검을 먼저 부름) |
| `suggest_datasets` | 학습 목적을 듣고 맞는 robomimic 데이터 추천 |
| `analyze_data` | 위치 편중, 거의 같은 시범, 품질 신호, 규칙 점검 |
| `recommend_budget` | 실험으로 확인된 추천 개수와 근거표 |
| `pending_analysis` | 분석이 끝났는지, 개수가 정해졌는지 확인 |
| `select_demos` | 위치 칸마다 비례 배분하고 칸 안에서 품질 점수 순으로 선별. 신호 가중치(0~3)를 바꿀 수 있고, 바꾼 선별은 "근거 없음"으로 표시 |
| `review_selection` | 개수 · 칸 배분 · 중복을 규칙으로 다시 검사 |
| `build_kit` | 선별 데이터, 학습 설정, 노트북을 묶은 학습 키트 (확정하고 검수를 통과한 결과만) |
| `judge_results` | 결과 파일 형식 검사, 무작위 · 전체와 비교, 우리 실험과 재현 비교 |
| `verify_report` | 최종 보고의 숫자를 도구 결과와 대조 |
| `past_experiments` | 지난 실험·점검 기록의 이름과 날짜 (gbrain 사본) |
| `log_event` | 모든 단계를 실행 기록에 남김 |

`research_evidence`(Paperclip 직원용 근거 모음)와 `ragas_eval`(평가 채점)은 채팅플로우 밖에서 씁니다. `train_evaluate`(학습 계획 만들기와 등록된 학습 결과 비교표)도 들어 있지만, 지금 채팅플로우에서는 `build_kit`과 `judge_results`가 그 역할을 맡아 쓰지 않습니다.

## 선별 방법

라벨 없이 로봇이 움직인 기록만으로 품질을 매깁니다. 능숙한 사람일수록 짧게 끝내고, 덜 머뭇거리고, 덜 돌아가고, 그리퍼를 덜 여닫습니다. 이 네 신호를 합친 품질 점수로, 물체 처음 위치 9칸마다 시범 수에 비례해 개수를 나눈 뒤 칸 안에서 점수 순으로 고릅니다. 숙련도 라벨은 선별에 쓰지 않고 결과를 확인하는 데만 씁니다.

![데이터셋 상세 화면](docs/images/web_can.png)

## 실행

필요한 것: Windows 11, Docker Desktop(Dify), conda 환경 `curation` (Python 3.10, h5py, numpy, pyarrow, `mcp[cli]<2`), Node.js(화면 빌드), OpenRouter API 키(Dify에 설정).

한 번에 켜기 (PowerShell, 이 폴더에서). Dify → MCP 도구 서버 → 화면 빌드 → 중계 서버 순서로 켜고 브라우저를 엽니다.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

- 화면 코드를 고쳤으면 `-Build`를 붙입니다. 끄기는 `scripts\stop.ps1`
- 접속: http://127.0.0.1:8900
- 공개 시범: `scripts\start_public.ps1`(접속 코드를 물어봄), 끄기는 `scripts\stop_public.ps1`. 준비물은 [specs/10_deploy](specs/10_deploy/)
- Dify에는 `dify/curation_chatflow.yml`을 가져오고, MCP 도구 주소는 `http://host.docker.internal:8800/mcp`로 등록합니다.

테스트

```powershell
conda run -n curation python -m pytest tests -q
```

흐름 설정의 코드 노드 테스트(`tests/test_flow_nodes.py`)는 PyYAML이 있는 환경에서 돌립니다.

![선별하기 화면](docs/images/web_select.png)

## 폴더

| 폴더 | 내용 |
|---|---|
| `curation_tools/` | MCP 도구 서버 |
| `dify/` | Dify 채팅플로우 설정 |
| `webapi/` | 중계 서버 |
| `web/` | 웹 화면 |
| `kaggle/`, `colab/` | 학습 · 평가 노트북 |
| `analysis/`, `results/` | 실험 분석 스크립트와 결과 |
| `gbrain/`, `hermes/` | 실험 기억 지식 문서, 학습 알림 |
| `paperclip/` | 멀티 에이전트 직원 설정 |
| `scripts/` | 켜기 · 끄기 스크립트 |
| `docs/` | 단계별 기록 (00~31) |
| `specs/` | 기말 단계별 요구사항, 계획, 점검 항목 |
| `eval/` | 질문셋과 정확도 평가 |
| `tests/` | 테스트 |
