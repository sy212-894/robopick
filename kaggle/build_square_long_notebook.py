"""B1b Square 장기 학습 노트북 생성 (specs/01_baseline/judgement_rules.md "추가 2026-12-05").

설치·데이터·학습 함수 셀은 지난 본 실험 노트북(03_square.ipynb)의 것을 그대로 쓰고, 설정과 실행 셀만 새로 쓴다.
신경망 설정과 시범 목록은 바꾸지 않는다. 바꾸는 것은 학습 길이, 학습 시드(파일럿), 시험 epoch와 위치다.

사용 (curation-agent 폴더, conda env curation):
  python kaggle/build_square_long_notebook.py <plan.json> pilot
  python kaggle/build_square_long_notebook.py <plan.json> main --epoch E --seeds 1 2
"""
import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from curation_tools import train_eval  # noqa: E402

BASE = REPO / "kaggle" / "03_square.ipynb"
SETS = ["curated_150", "random_150", "train"]
PILOT = {"num_epochs": 2000, "seed": 101, "sets": ["train", "random_150"],
         "eval_epochs": [400, 800, 1200, 1600, 2000], "eval_n": 30, "eval_seed": 99000}
MAIN = {"sets": SETS, "base_epoch": 600, "eval_n": 100, "eval_seed": 12395, "seeds": [1, 2, 3]}


def settings(mode: str, epoch: int | None = None, seeds: list[int] | None = None) -> dict:
    if mode == "pilot":
        return {"num_epochs": PILOT["num_epochs"], "eval_n": {e: PILOT["eval_n"] for e in PILOT["eval_epochs"]},
                "eval_seed": PILOT["eval_seed"], "jobs": [(s, PILOT["seed"]) for s in PILOT["sets"]]}
    if epoch not in PILOT["eval_epochs"]:
        raise ValueError(f"E는 파일럿에서 시험한 epoch여야 한다: {PILOT['eval_epochs']}")
    seeds = seeds or MAIN["seeds"]
    if not set(seeds) <= set(MAIN["seeds"]):
        raise ValueError("본 실험 학습 시드는 1, 2, 3이다")
    epochs = sorted({MAIN["base_epoch"], epoch})
    return {"num_epochs": epochs[-1], "eval_n": {e: MAIN["eval_n"] for e in epochs}, "eval_seed": MAIN["eval_seed"],
            "jobs": [(s, seed) for seed in seeds for s in MAIN["sets"]], "judge_epoch": epoch}


def make_plan(plan: dict, mode: str, s: dict) -> dict:
    """지난 계획의 시범 목록은 그대로 두고 설정을 바꾼 계획. 지문이 달라져 모델과 결과가 섞이지 않는다."""
    sets = {k: plan["sets"][k] for k in SETS}
    config = {"algo": "bc_rnn", "num_epochs": s["num_epochs"], "steps_per_epoch": 100, "batch_size": 100,
              "seed": 1, "rollout_horizon": 400, "rollout_n": s["eval_n"][max(s["eval_n"])]}
    if "judge_epoch" in s:
        config["judge_epoch"] = s["judge_epoch"]
    # 본 실험을 시드별로 나눠도 지문이 같도록 학습 시드 목록은 넣지 않는다
    fp = train_eval.fingerprint(sets, {**config, "mode": mode}, plan["dataset"]["sha256"])
    return {"fingerprint": fp, "run_id": plan["run_id"], "dataset": plan["dataset"], "config": config,
            "order": SETS, "sets": sets}


def _code(cid: str, text: str) -> dict:
    return {"cell_type": "code", "id": cid, "metadata": {}, "execution_count": None, "outputs": [],
            "source": text.strip("\n").splitlines(keepends=True)}


def _swap(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"지난 노트북에서 바꿀 곳을 찾지 못했다: {old[:40]!r}")
    return text.replace(old, new)


PARTIAL = """    rows = {}
    for ep in eval_epochs:
        part = f'{dst}/eval_{ep}.json'   # epoch 하나 시험할 때마다 저장 (끊겨도 끝난 시험은 다시 하지 않는다)
        if os.path.exists(part):
            rows[str(ep)] = json.load(open(part))
            continue
        t1 = time.time()
        o = evaluate(ckpts[ep], eval_n[ep], cfg['rollout_horizon'])
        rows[str(ep)] = {'success': sum(o), 'rollouts': len(o), 'outcomes': o, 'eval_sec': round(time.time() - t1)}
        json.dump(rows[str(ep)], open(part, 'w'))
        print('[시험]', set_name, seed, ep, f"{sum(o)}/{len(o)}", flush=True)
    return train_sec, rows"""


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

PREFLIGHT = """
# 6b. 사전 점검: 아주 짧은 학습과 시험 1회. 설치나 환경 문제를 긴 학습 전에 드러낸다 (결과에는 쓰지 않는다)
import contextlib, glob, shutil, time
t0 = time.time()
pre = dict(PLAN['config'], num_epochs=1, steps_per_epoch=2, seed=1)
pre_dir = f'{WORK}/preflight'
shutil.rmtree(pre_dir, ignore_errors=True)
# robomimic의 train은 출력 통로(sys.stdout)를 바꾼 채 돌려주지 않아 뒤 칸의 출력이 이 칸에 찍힌다. 감싸서 원래대로 돌린다
os.makedirs(f'{WORK}/logs', exist_ok=True)
with open(f'{WORK}/logs/preflight.log', 'w') as lf, contextlib.redirect_stdout(lf), contextlib.redirect_stderr(lf):
    train(make_config(pre, 'train', pre_dir, 1), device=DEV)
    evaluate(sorted(glob.glob(f'{pre_dir}/**/models/model_epoch_1.pth', recursive=True))[-1], 1, 5)
print('[결과] 사전 점검 통과', round(time.time() - t0), '초', flush=True)
"""


def install_cell(text: str) -> str:
    for old, new in INSTALL_FIXES:
        text = _swap(text, old, new)
    return text


def build(plan: dict, mode: str, epoch: int | None = None, seeds: list[int] | None = None) -> dict:
    s = settings(mode, epoch, seeds)
    body = make_plan(plan, mode, s)
    base = {c["id"]: "".join(c["source"]) for c in json.loads(BASE.read_text(encoding="utf-8"))["cells"]}
    functions = _swap(base["s6"], "EVAL_SEED = 12345", f"EVAL_SEED = {s['eval_seed']}")
    start = functions.index("    rows = {}\n    for ep in eval_epochs:")
    end = functions.index("    return train_sec, rows") + len("    return train_sec, rows")
    functions = functions[:start] + PARTIAL + functions[end:]
    intro = {"cell_type": "markdown", "id": "intro", "metadata": {}, "source": [
        f"# B1b Square 장기 학습: {mode}\n", "\n",
        "- 규칙: 저장소 `specs/01_baseline/judgement_rules.md`의 \"추가 2026-12-05\"\n",
        "- 세션 설정: GPU T4, Internet on. 실행은 Save Version -> Save & Run All (창을 닫아도 계속 돈다)\n",
        f"- 결과: `/kaggle/working/square/results_{mode}_{body['fingerprint']}.json` (버전의 Output에서 내려받는다)\n"]}
    setup = f"""
# 3. 학습 계획 + 설정 (build_square_long_notebook.py가 만든 값. 손으로 고치지 않는다)
MODE = '{mode}'
PLAN_B64 = '{train_eval.compact_plan({**body, "fingerprint": body["fingerprint"]})}'
import json, base64, zlib, os
PLAN = json.loads(zlib.decompress(base64.b64decode(PLAN_B64)))
SETS = {{k: [f'demo_{{i}}' for i in v] for k, v in PLAN['sets'].items()}}
OUTDIR = '/kaggle/working/square'
CKPT = f'{{OUTDIR}}/ckpt_{{PLAN["fp"]}}'
os.makedirs(CKPT, exist_ok=True)
JOBS = {s['jobs']}
EVAL_N = {s['eval_n']}
print('[결과] 지문', PLAN['fp'], '| 모드', MODE, '| 실행', len(JOBS), JOBS)
print('[결과] 설정', PLAN['config'], '| 시험', EVAL_N, '| 위치 난수', {s['eval_seed']})
import subprocess
print('[결과] robomimic 커밋', subprocess.run(['git', '-C', f'{{WORK}}/src/robomimic', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip())
"""
    cells = [intro, _code("s1", base["s1"]), _code("s2", install_cell(base["s2"])), _code("s3", setup), _code("s4", base["s4"]),
             _code("s5", base["s5"]), _code("s6", functions), _code("s6b", PREFLIGHT),
             _code("s7", base["s7"])]
    meta = json.loads(BASE.read_text(encoding="utf-8"))["metadata"]
    return {"cells": cells, "metadata": meta, "nbformat": 4, "nbformat_minor": 5}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("plan", type=Path, help="지난 Square 선별 실행의 plan/plan.json")
    p.add_argument("mode", choices=["pilot", "main"])
    p.add_argument("--epoch", type=int, help="main: 파일럿으로 고른 E")
    p.add_argument("--seeds", type=int, nargs="*", help="main: 이 노트북에서 돌릴 학습 시드")
    a = p.parse_args()
    nb = build(json.loads(a.plan.read_text(encoding="utf-8")), a.mode, a.epoch, a.seeds)
    tail = "pilot" if a.mode == "pilot" else "main_s" + "".join(map(str, a.seeds or MAIN["seeds"]))
    out = REPO / "kaggle" / f"08_square_long_{tail}.ipynb"
    out.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
    print("written", out)


if __name__ == "__main__":
    main()
