"""학습 키트: 사용자가 자기 환경(Colab, Kaggle, 리눅스 서버)에서 바로 돌릴 수 있는 학습 묶음을 만든다.

키트 = 고른 데이터 파일(필터 키 포함) + 학습 설정 파일 + 노트북 4종 + 사용법
- "선별 데이터로 학습"(train_curated.ipynb): 선별 묶음 1개만 학습 → 결과를 올리면 "결과 확인"
- "선별·무작위·전체 비교 학습"(train_compare.ipynb): 3묶음 학습(약 3배 시간) → 결과를 올리면 "선별 효과 판정"
노트북은 Square 노트북(kaggle/03_square.ipynb)의 설치·학습·평가 셀을 그대로 쓰고, 환경 판단·계획·데이터 셀만 새로 만든다.
- "빠른 시험"(train_quick.ipynb): 학습은 정식과 같고 마지막에 30번만 시험 → 5%p 하락은 판정하지 않는다
- "확인 학습"(train_confirm.ipynb): 60개·고른 개수·추천 개수·전체를 중간 평가 epoch까지만 학습 → "확인용, 판정 아님"
노트북은 모두 실행 중 GPU 메모리 최댓값과 설치·학습·시험 시간을 결과 파일에 남긴다.
정식 평가는 그동안의 실험과 같다: 마지막 epoch 시험 100회(중간 epoch 30회), 시험마다 시작 위치·행동 난수를 12345+i로 고정
(그래서 우리 실험·다른 사용자 결과와 같은 위치끼리 짝지어 비교할 수 있다).
"""
from __future__ import annotations

import json
from pathlib import Path

from curation_tools import evidence as E
from curation_tools import plans as P
from curation_tools import select_demos as S
from curation_tools import train_eval as T

REPO = Path(__file__).resolve().parent.parent
FINAL_N, EARLY_N = 100, 30  # 1주차 최종 평가 기준 (계획의 rollout_n과 상관없이 고정, 한계 보완 실험과 같음)
SHORT_N = 30  # 빠른 시험과 확인 학습의 시험 횟수 (정식 시험 위치의 앞 30개)
CONFIRM_SMALL = 60
MODES = {"curated": "main", "compare": "main", "quick": "quick", "confirm": "confirm"}
MEASURED_PATH = Path(__file__).resolve().parent / "data" / "measured.json"  # 키트를 실제로 돌려 잰 GPU 메모리
KINDS = {
    "curated": {"file": "train_curated.ipynb", "title": "선별 데이터로 학습", "after": "결과 확인 (성공률과 근거표의 비슷한 실험)"},
    "compare": {"file": "train_compare.ipynb", "title": "선별·무작위·전체 비교 학습", "after": "선별 효과 판정 (무작위보다 나은지, 전체 대비 하락 5%p 이내인지)"},
    "quick": {"file": "train_quick.ipynb", "title": "빠른 시험", "after": "빠른 시험 결과 (30번 시험, 5%p 하락 판정 안 함)"},
    "confirm": {"file": "train_confirm.ipynb", "title": "확인 학습", "after": "확인용 결과 (판정 아님)"},
}
ALL_TITLE = "전체 데이터로 학습"  # 후보를 모두 고른 경우: 선별한 것이 없으므로 비교 노트북도 없다


def curated_set(plan: dict) -> str:
    return next(n for n in plan["order"] if n.startswith("curated"))


def selects_all(plan: dict) -> bool:
    return len(plan["sets"][curated_set(plan)]) == len(plan["sets"]["train"])


def kit_kinds(plan: dict) -> dict:
    if selects_all(plan):
        after = {"after": "결과 확인 (성공률, 근거 없음)"} if P.no_evidence_note(plan["dataset"]["name"]) else {}
        return {"curated": {**KINDS["curated"], "title": ALL_TITLE, **after}, "quick": KINDS["quick"], "confirm": KINDS["confirm"]}
    if plan.get("weights") or P.no_evidence_note(plan["dataset"]["name"]):
        return {**KINDS, "curated": {**KINDS["curated"], "after": "결과 확인 (성공률, 근거 없음)"}}
    return KINDS


def default_jobs(plan: dict) -> list[tuple[str, int]]:
    return [(name, plan["config"].get("seed", 1)) for name in plan["order"]]


def kit_jobs(plan: dict, kind: str) -> list[tuple[str, int]]:
    seed = plan["config"].get("seed", 1)
    cur = curated_set(plan)
    if kind == "confirm":
        return [(name, seed) for name in plan["confirm"]["sets"]]
    if kind in ("curated", "quick"):
        return [(cur, seed)]
    rnd = next(n for n in plan["order"] if n.startswith("random_") and n != "random_frames")
    return [(cur, seed), (rnd, seed), ("train", seed)]


def eval_n(plan: dict, kind: str = "curated") -> dict[int, int]:
    c = plan["config"]
    if kind == "quick":
        return {c["num_epochs"]: SHORT_N}
    if kind == "confirm":
        return {c["early_eval_epoch"]: SHORT_N}
    return {c["early_eval_epoch"]: EARLY_N, c["num_epochs"]: FINAL_N}


def confirm_sets(plan: dict, run_dir: Path) -> dict:
    """확인 학습의 묶음: 60개, 고른 개수, 추천 개수(있으면), 전체. 같은 개수는 하나. 고를 때와 같은 가중치를 쓴다.
    계획 지문에는 넣지 않는다 (정식 학습의 묶음은 그대로)."""
    sel = json.loads((run_dir / "selection.json").read_text(encoding="utf-8"))
    analysis = json.loads((run_dir.parent / sel["analysis_run_id"] / "analysis.json").read_text(encoding="utf-8"))
    pool = S.candidates(analysis["demos"])
    cur = curated_set(plan)
    chosen, n = len(plan["sets"][cur]), len(pool)
    weights = tuple(plan["weights"]) if plan.get("weights") else None
    rec = E.recommend(plan["dataset"]["name"])["budget"]
    out = {}
    for b in sorted({x for x in (CONFIRM_SMALL, chosen, rec) if x and x < n}):
        out[cur if b == chosen else f"curated_{b}"] = plan["sets"][cur] if b == chosen else S.curated_ids(pool, b, weights=weights)
    out["train"] = plan["sets"]["train"]
    return {"epoch": plan["config"]["early_eval_epoch"], "eval_n": SHORT_N, "sets": out}


def confirm_plan(plan: dict) -> dict:
    """확인 학습 노트북과 판정이 쓰는 계획: 같은 지문, 묶음과 학습 길이만 다르다."""
    c = plan["confirm"]
    return {**plan, "config": {**plan["config"], "num_epochs": c["epoch"]}, "sets": c["sets"], "order": list(c["sets"])}


def memory_line() -> str:
    if not MEASURED_PATH.exists():
        return "GPU 메모리: 측정 안 됨 (노트북을 실행하면 결과 파일에 최댓값이 남는다)"
    m = json.loads(MEASURED_PATH.read_text(encoding="utf-8"))
    return (f"GPU 메모리: 최대 약 {m['gpu_memory_peak_mb'] / 1024:.1f}GB 사용 "
            f"({m['gpu_name']}, {m.get('dataset')} {m.get('method')} 실행에서 잰 값. 데이터와 환경에 따라 다를 수 있다)")


def data_filename(plan: dict) -> str:
    return f"{plan['dataset']['name']}_curated.hdf5"


ENV_CELL = """
# 0. 실행 환경 판단 (Colab, Kaggle, 그 밖의 리눅스) → 결과·작업 폴더를 맞춘다. 위에서부터 실행만 하면 된다
import os, sys
if os.path.exists('/kaggle'):
    ENV, BASE, WORK = 'kaggle', '/kaggle/working', '/kaggle/temp'
elif 'google.colab' in sys.modules or os.path.exists('/content'):
    ENV, BASE, WORK = 'colab', '/content', '/content/work'
else:
    ENV = 'local'
    BASE = os.path.abspath('.')
    WORK = os.path.join(BASE, 'work')
os.makedirs(WORK, exist_ok=True)
# 화면 없는 서버용 렌더링. 화면이 있는 리눅스에서 오류가 나면 'glfw'로 바꾼다. 윈도우에서 직접 실행은 보장하지 않는다
os.environ.setdefault('MUJOCO_GL', 'egl')
print('[결과] 환경', ENV, '| 결과 폴더', BASE, '| 작업 폴더', WORK)
"""

GPU_CELL = """
# 1. GPU 확인 (없어도 돌지만 아주 느리다)
import torch
print('[결과] python', sys.version.split()[0], '| torch', torch.__version__, '| GPU', torch.cuda.get_device_name(0) if torch.cuda.is_available() else '없음')
"""


def _code(cid: str, text: str) -> dict:
    return {"cell_type": "code", "id": cid, "metadata": {}, "execution_count": None, "outputs": [],
            "source": text.strip("\n").splitlines(keepends=True)}


def _md(cid: str, text: str) -> dict:
    return {"cell_type": "markdown", "id": cid, "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)}


RESOURCE_CELL = """
# 6-2. GPU 메모리와 시간 기록 (결과 파일의 resources에 남긴다)
import subprocess, threading, time
def _gpu_sample():
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=memory.used,memory.total,name', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, timeout=10).stdout
        rows = [[x.strip() for x in line.split(',')] for line in out.strip().splitlines()]
        used, total, name = max(rows, key=lambda r: int(r[0]))   # GPU가 여럿이면 가장 많이 쓰는 것
        return int(used), int(total), name
    except Exception:
        return None
_first = _gpu_sample()
GPU_PEAK = {'before': _first[0] if _first else None, 'peak': _first[0] if _first else None,
            'total': _first[1] if _first else None, 'name': _first[2] if _first else None}
def _watch():
    while True:
        s = _gpu_sample()
        if s and (GPU_PEAK['peak'] is None or s[0] > GPU_PEAK['peak']):
            GPU_PEAK.update(peak=s[0], total=s[1], name=s[2])
        time.sleep(2)
threading.Thread(target=_watch, daemon=True).start()
RUN_START = time.time()
def resources():
    return {'gpu_name': GPU_PEAK['name'], 'gpu_memory_before_mb': GPU_PEAK['before'], 'gpu_memory_peak_mb': GPU_PEAK['peak'],
            'gpu_memory_total_mb': GPU_PEAK['total'], 'setup_sec': SETUP_SEC, 'run_sec': round(time.time() - RUN_START)}
print('[결과] GPU 메모리 기록 시작', GPU_PEAK)
"""


# 2026-12-05 파일럿 첫 실행(Version #2)이 설치 단계에서 실패해 바꾼 곳. 지난 노트북의 설치 셀에서 이 세 곳만 바꾼다
INSTALL_FIXES = [
    # /kaggle/temp가 없는 이미지가 있어 먼저 만든다
    ("%cd {WORK}\n", "import os\nos.makedirs(WORK, exist_ok=True)\n%cd {WORK}\n"),
    # egl_probe 빌드 실패가 같은 줄의 다른 패키지 설치까지 막아서 따로 설치한다 (저차원 시험에는 쓰지 않는다)
    ("matplotlib egl_probe huggingface_hub transformers diffusers\n",
     "matplotlib huggingface_hub transformers diffusers\n"
     "!CMAKE_POLICY_VERSION_MINIMUM=3.5 pip install -q egl_probe || echo '[주의] egl_probe 설치 실패 (저차원 시험에는 필요 없음)'\n"),
    # 새 mujoco의 플러그인 파일이 남아 3.3.0이 로딩되지 않아서, 폴더를 지우고 새로 설치한다
    ('!pip install -q --no-deps --force-reinstall "mujoco==3.3.0"\n',
     "import site, shutil\n"
     "!pip uninstall -y -q mujoco\n"
     "for d in site.getsitepackages():\n"
     "    shutil.rmtree(os.path.join(d, 'mujoco'), ignore_errors=True)\n"
     '!pip install -q --no-deps --no-cache-dir "mujoco==3.3.0"\n'),
]

PREFLIGHT_CELL = """
# 6-3. 사전 점검: 아주 짧은 학습과 시험 1회. 설치나 환경 문제를 긴 학습 전에 드러낸다 (결과에는 쓰지 않는다)
import glob, shutil, time
t0 = time.time()
pre = dict(PLAN['config'], num_epochs=1, steps_per_epoch=2, seed=1)
pre_dir = f'{WORK}/preflight'
shutil.rmtree(pre_dir, ignore_errors=True)
train(make_config(pre, 'train', pre_dir, 1), device=DEV)
evaluate(sorted(glob.glob(f'{pre_dir}/**/models/model_epoch_1.pth', recursive=True))[-1], 1, 5)
print('[결과] 사전 점검 통과', round(time.time() - t0), '초', flush=True)
"""


def fix_install(text: str) -> str:
    for old, new in INSTALL_FIXES:
        assert text.count(old) == 1, f"설치 셀 형식이 바뀌었다: {old[:40]!r}"
        text = text.replace(old, new)
    return text


def build_notebook(plan: dict, jobs: list[tuple[str, int]], kind: str = "curated") -> dict:
    base = json.loads((REPO / "kaggle/03_square.ipynb").read_text(encoding="utf-8"))
    cells = {c["id"]: c for c in base["cells"]}
    info = kit_kinds(plan)[kind]
    mode, evals = MODES[kind], eval_n(plan, kind)
    nb_plan = confirm_plan(plan) if kind == "confirm" else plan
    trials = ", ".join(f"{e} epoch 모델로 {n}회" for e, n in evals.items())
    intro = _md("intro", f"""
# 학습 키트: {info['title']}

- 데이터 `{plan['dataset']['name']}`, 학습 계획 지문 `{plan['fingerprint']}`, 학습 {len(jobs)}개: {', '.join(n for n, _ in jobs)}
- Colab, Kaggle, 리눅스 GPU 서버에서 위에서부터 차례로 실행한다. 첫 셀이 환경을 알아서 경로를 맞춘다
- 키트의 데이터 파일 `{data_filename(plan)}`을 이 노트북과 같은 폴더(Kaggle은 입력 데이터)에 두면 그 파일을 쓰고, 없으면 원본을 내려받아 같은 묶음을 만든다
- 평가: 시뮬레이터(robosuite)에서 {trials} 시험, 시험마다 시작 위치·행동 난수를 12345+i로 고정
- 끝나면 결과 폴더의 `results_{mode}_{plan['fingerprint']}.json`을 에이전트에 올리면 {info['after']}을 받는다
- 실제 로봇 데이터는 학습은 되지만 이 노트북이 성공률을 잴 수 없다 (시뮬레이터가 필요)
""")
    s2 = (fix_install("".join(cells["s2"]["source"])).replace("WORK = '/kaggle/temp'\n", "")
          .replace("작업 폴더만 /kaggle/temp", "작업 폴더는 0번 셀이 정한 WORK"))
    assert "/kaggle/temp" not in s2, "설치 셀 형식이 바뀌었다"
    s2 = s2.rstrip("\n") + "\nSETUP_SEC = round(time.time() - t0)\n"
    job_lines = f"JOBS = {[tuple(j) for j in jobs]!r}"
    if kind == "quick" and not selects_all(plan):
        job_lines = (f"COMPARE = False  # True로 바꾸면 선별·무작위·전체를 모두 학습한다 (약 3배 시간)\n"
                     f"JOBS = {[tuple(j) for j in kit_jobs(plan, 'compare')]!r} if COMPARE else {[tuple(j) for j in jobs]!r}")
    suffix = "_confirm" if kind == "confirm" else ""
    plan_cell = _code("s3", f"""
# 3. 학습 계획 + 실행 목록 (에이전트가 만든 셀)
MODE = '{mode}'
KIT = '{kind}'
PLAN_B64 = '{T.compact_plan(nb_plan)}'
import json, base64, zlib
PLAN = json.loads(zlib.decompress(base64.b64decode(PLAN_B64)))
SETS = {{k: [f'demo_{{i}}' for i in v] for k, v in PLAN['sets'].items()}}
OUTDIR = f'{{BASE}}/curation_results'
CKPT = f'{{OUTDIR}}/ckpt_{{PLAN["fp"]}}{suffix}'
os.makedirs(CKPT, exist_ok=True)
{job_lines}
EVAL_N = {evals!r}
print('[결과] 데이터', PLAN['dataset'], '| 지문', PLAN['fp'], '| 실행', len(JOBS), JOBS, '| 평가', EVAL_N)
""")
    data_cell = _code("s4", f"""
# 4. 데이터: 키트의 데이터 파일이 있으면 그대로 쓰고, 없으면 원본을 내려받아 묶음별 필터 키를 넣는다
import glob, shutil, h5py, numpy as np
DATA_FILE = '{data_filename(plan)}'
found = next((p for p in [os.path.join(BASE, DATA_FILE), os.path.abspath(DATA_FILE)] + glob.glob(f'/kaggle/input/**/{{DATA_FILE}}', recursive=True)
              if os.path.exists(p)), None)
os.makedirs(f'{{WORK}}/data', exist_ok=True)
PDATA = f'{{WORK}}/data/plan.hdf5'
if found:
    shutil.copy(found, PDATA)
elif PLAN.get('hf_path'):
    src = f"{{WORK}}/data/{{PLAN['dataset']}}.hdf5"
    if not os.path.exists(src):
        !wget -q -O {{src}} 'https://huggingface.co/datasets/robomimic/robomimic_datasets/resolve/main/{{PLAN["hf_path"]}}?download=true'
    shutil.copy(src, PDATA)
else:
    raise SystemExit(f'키트의 데이터 파일 {{DATA_FILE}}을 이 노트북과 같은 폴더에 올려 주세요 (내려받을 원본이 없는 데이터)')
with h5py.File(PDATA, 'a') as f:
    for k, ids in SETS.items():
        if f'mask/{{k}}' in f:
            del f[f'mask/{{k}}']
        f.create_dataset(f'mask/{{k}}', data=np.array(ids, dtype='S'))
    print('[결과] 데이터', found or 'Hugging Face 원본', '| 필터 키', {{k: len(f[f'mask/{{k}}']) for k in SETS}})
""")
    config_cell = _code("s6b", """
# 6-1. 실제로 쓰는 robomimic 설정을 결과 폴더에 저장 (robomimic train.py --config 로도 쓸 수 있다)
for name, seed in JOBS:
    c = make_config(dict(PLAN['config'], seed=seed), name, f'{CKPT}/{name}_s{seed}', PLAN['config']['num_epochs'])
    open(f'{OUTDIR}/robomimic_config_{name}.json', 'w').write(c.dump())
print('[결과] 설정 파일', sorted(glob.glob(f'{OUTDIR}/robomimic_config_*.json')))
""")
    s7 = "".join(cells["s7"]["source"])
    for a, b in (("'platform': 'kaggle'", "'platform': ENV, 'kit': KIT"),
                 ("    with open(OUT + '.tmp', 'w') as f:", "    doc['resources'] = resources()\n    with open(OUT + '.tmp', 'w') as f:"),
                 ("print('[결과] 완료', len(doc['runs']), '개 →', OUT)",
                  "print('[결과] 완료', len(doc['runs']), '개 →', OUT)\nprint('이 결과 파일을 에이전트에 올리면 판정·결과 확인을 받는다:', OUT)")):
        assert a in s7, "실행 셀 형식이 바뀌었다"
        s7 = s7.replace(a, b)
    order = [intro, _code("s0", ENV_CELL), _code("s1", GPU_CELL), _code("s2", s2), plan_cell, data_cell,
             cells["s6"], config_cell, _code("s6c", RESOURCE_CELL), _code("s6d", PREFLIGHT_CELL), _code("s7", s7)]
    return {"cells": order, "metadata": base["metadata"], "nbformat": 4, "nbformat_minor": 5}


def train_settings(plan: dict) -> dict:
    """키트의 학습 설정 파일: robomimic 설정 항목 이름으로 적은 우리 학습 설정과 평가 방법."""
    c = plan["config"]
    return {
        "fingerprint": plan["fingerprint"], "dataset": plan["dataset"]["name"], "data_file": data_filename(plan),
        "filter_keys": {k: len(v) for k, v in plan["sets"].items()},
        "robomimic": {"algo_name": "bc", "algo.rnn.enabled": c["algo"] == "bc_rnn", "algo.rnn.horizon": 10,
                      "algo.rnn.hidden_dim": 400, "algo.rnn.num_layers": 2, "algo.gmm.enabled": True, "algo.actor_layer_dims": [],
                      "train.seq_length": 10, "train.num_epochs": c["num_epochs"], "experiment.epoch_every_n_steps": c["steps_per_epoch"],
                      "train.batch_size": c["batch_size"], "train.seed": c.get("seed", 1), "train.hdf5_filter_key": "<묶음 이름>",
                      "observation.modalities.obs.low_dim": ["robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos", "object"]},
        "evaluation": {"epochs": {str(k): v for k, v in eval_n(plan).items()}, "horizon": c["rollout_horizon"],
                       "seed": "시험 i마다 numpy·torch 난수 12345+i", "success": "환경의 is_success()['task']"},
        "note": "노트북이 실행될 때 robomimic 전체 설정 파일(robomimic_config_<묶음>.json)도 결과 폴더에 저장한다",
    }


README_CHOICE = """1. 노트북 하나를 고른다
   - train_curated.ipynb : 고른 데이터로 1번 학습. 결과를 올리면 성공률과 근거(비슷한 실험 결과)를 보여 준다
   - train_compare.ipynb : 고른 데이터·같은 개수 무작위·전체 데이터를 각각 학습(약 3배 시간). 결과를 올리면 선별 효과를 판정한다"""

README_CUSTOM = """1. 노트북 하나를 고른다 (선별 가중치를 바꿨음: {weights}. 이렇게 고른 학습 실험은 없다 → 근거 없음)
   - train_curated.ipynb : 고른 데이터로 1번 학습. 결과를 올리면 성공률만 보여 준다
   - train_compare.ipynb : 고른 데이터·같은 개수 무작위·전체 데이터를 각각 학습(약 3배 시간). 결과를 올리면 선별 효과를 판정한다
     (이 선별이 나은지 확인하려면 이 노트북이 필요하다)"""

README_ALL = """1. train_curated.ipynb 하나로 전체 데이터를 1번 학습한다 (선별하지 않았으므로 비교 노트북은 없다).
   결과를 올리면 성공률과 근거(비슷한 실험 결과)를 보여 준다"""

README_SHORT = """   시간이 부족하거나 먼저 돌아가는지 보려면
   - train_quick.ipynb : 정식과 같은 학습, 시험은 마지막에 30번. 오차가 크고 5%p 하락은 판정하지 않는다 (예상 약 {quick}분)
   - train_confirm.ipynb : {sets}를 {epoch} epoch까지만 학습해 30번 시험. 확인용이며 판정하지 않는다 (예상 약 {confirm}분)"""

README = """학습 키트 사용법

{choice}
{short}
2. Colab, Kaggle 또는 리눅스 GPU 서버에서 노트북을 열고, 데이터 파일({data})을 노트북과 같은 폴더에 둔다
   (Kaggle은 "Add Input"으로 올린다. 파일이 없으면 노트북이 원본을 내려받아 같은 묶음을 만든다 - 원본을 내려받을 수 있는 데이터만)
3. 위에서부터 차례로 실행한다. 첫 셀이 환경을 알아서 경로를 맞춘다
4. 끝나면 결과 폴더(curation_results)의 결과 파일을 에이전트 웹 화면에 올린다
   (정식 results_main_{fp}.json, 빠른 시험 results_quick_{fp}.json, 확인 학습 results_confirm_{fp}.json)

학습 설정: train_settings.json (robomimic 설정 항목 이름). 예상 시간: 정식 학습 묶음 하나에 {minutes}
{memory}
주의: 윈도우에서 직접 실행은 보장하지 않는다. 실제 로봇 데이터는 학습은 되지만 노트북이 성공률을 잴 수 없다
"""


def build_kit(run_dir: Path) -> dict:
    """선별 실행 폴더(plan 포함)에 kit/ 폴더를 만들고 파일 목록을 돌려준다. 데이터 파일은 선별이 만든 복사본을 가리킨다."""
    plan = json.loads((run_dir / "plan" / "plan.json").read_text(encoding="utf-8"))
    out = run_dir / "kit"
    out.mkdir(exist_ok=True)
    files = {}
    name = plan["dataset"]["name"]
    formal, quick, short = P.method_minutes(name, len(plan["sets"][curated_set(plan)]))
    per_run = {"curated": formal, "compare": formal, "quick": quick, "confirm": short}
    plan["confirm"] = confirm_sets(plan, run_dir)
    (run_dir / "plan" / "plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    for kind, info in kit_kinds(plan).items():
        jobs = kit_jobs(plan, kind)
        nb = build_notebook(plan, jobs, kind)
        (out / info["file"]).write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
        files[info["file"]] = {"kind": kind, "title": info["title"], "runs": len(jobs),
                              "minutes": per_run[kind] * len(jobs), "after": info["after"]}
        if kind == "quick" and not selects_all(plan):
            files[info["file"]]["compare_minutes"] = quick * len(kit_jobs(plan, "compare"))
    (out / "train_settings.json").write_text(json.dumps(train_settings(plan), ensure_ascii=False, indent=1), encoding="utf-8")
    if selects_all(plan):
        choice = README_ALL
    elif plan.get("weights"):
        choice = README_CUSTOM.format(weights=S.weights_text(plan["weights"]))
    else:
        choice = README_CHOICE
    labels = ", ".join(f"전체 {len(v)}개" if k == "train" else f"{len(v)}개" for k, v in plan["confirm"]["sets"].items())
    short_text = README_SHORT.format(quick=quick, confirm=files["train_confirm.ipynb"]["minutes"], sets=labels, epoch=plan["confirm"]["epoch"])
    note = P.no_evidence_note(name).replace("**", "")
    if note:  # 실험이 없는 데이터에 "비슷한 실험 결과를 보여 준다"고 쓰지 않는다
        choice = choice.replace("성공률과 근거(비슷한 실험 결과)를 보여 준다", "성공률만 보여 준다 (근거 없음)")
    text = README.format(choice=choice, short=short_text, data=data_filename(plan), fp=plan["fingerprint"],
                         minutes=f"T4 GPU 예상 약 {formal}분", memory=memory_line())
    (out / "README.txt").write_text(text + (f"\n{note}\n" if note else ""), encoding="utf-8")
    data = run_dir / data_filename(plan)
    manifest = {"run_id": plan["run_id"], "fingerprint": plan["fingerprint"], "dataset": plan["dataset"]["name"],
                "kit_files": {**files, "train_settings.json": {"title": "학습 설정"}, "README.txt": {"title": "사용법"}},
                "data_file": {"file": data.name, "exists": data.exists(), "size_mb": round(data.stat().st_size / 1e6, 1) if data.exists() else None},
                "minutes_per_run": formal, "can_download_original": bool(plan["dataset"].get("hf_path")),
                "confirm": {"epoch": plan["confirm"]["epoch"], "eval_n": SHORT_N,
                            "sets": {k: len(v) for k, v in plan["confirm"]["sets"].items()}},
                "no_evidence_note": P.no_evidence_note(name)}
    (out / "kit.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifest
