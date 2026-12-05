"""2단계 B1(Square 본 실험)·B2(Lift) 노트북 생성 (specs/01_baseline/judgement_rules.md "B1, B2 본 실험을 시작하기 전에 정함").

설치·데이터·학습 함수·실행 셀은 지난 본 실험 노트북(03_square.ipynb)의 것을 쓰고, 설정 셀을 새로 쓴다.
신경망 설정과 시범 목록은 바꾸지 않는다.

사용 (curation-agent 폴더, conda env curation):
  python kaggle/build_stage2_notebooks.py b1       <Square 계획 plan.json>
  python kaggle/build_stage2_notebooks.py b2_pilot <Lift 계획 plan.json>
  python kaggle/build_stage2_notebooks.py b2_main  <Lift 계획 plan.json> --epoch E
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from build_square_long_notebook import BASE, PARTIAL, PREFLIGHT, _code, _swap, install_cell  # noqa: E402
from analysis import judge_stage2 as J  # noqa: E402
from curation_tools import train_eval  # noqa: E402

SOURCE_FINGERPRINT = {"square_mh": "7d9cc28398190719", "lift_mh": "0a5014514363053b"}  # 시범 목록의 출처 계획
OUT_LINE = 'OUT = f"{OUTDIR}/results_{MODE}_{PLAN[\'fp\']}.json"'


def settings(mode: str, epoch: int | None = None) -> list[dict]:
    """노트북마다의 설정. 본 실험은 학습 시드마다 노트북 하나."""
    if mode == "b2_pilot":
        return [{"tag": "", "dataset": "lift_mh", "num_epochs": max(J.PILOT_EPOCHS),
                 "eval_n": {e: J.PILOT_N for e in J.PILOT_EPOCHS}, "eval_seed": J.PILOT_SEED,
                 "jobs": [("train", 1), ("random_150", 1)], "extra": {}}]
    if mode == "b1":
        dataset, ep, extra = "square_mh", J.EXPERIMENTS["b1"]["epoch"], {}
    elif mode == "b2_main":
        if epoch not in J.PILOT_EPOCHS:
            raise ValueError(f"E는 파일럿에서 시험한 epoch여야 한다: {J.PILOT_EPOCHS}")
        dataset, ep, extra = "lift_mh", epoch, {"judge_epoch": epoch}
    else:
        raise ValueError(f"모르는 모드: {mode}")
    return [{"tag": f"_s{seed}", "dataset": dataset, "num_epochs": ep, "eval_n": {ep: J.EVAL_N},
             "eval_seed": J.EVAL_SEED, "jobs": [(s, seed) for s in J.SETS], "extra": extra} for seed in J.SEEDS]


def make_plan(plan: dict, mode: str, s: dict) -> dict:
    if plan["dataset"]["name"] != s["dataset"] or plan["fingerprint"] != SOURCE_FINGERPRINT[s["dataset"]]:
        raise ValueError(f"{s['dataset']}의 정해 둔 계획(지문 {SOURCE_FINGERPRINT[s['dataset']]})이 아니다")
    sets = {k: plan["sets"][k] for k in J.SETS}
    config = {"algo": "bc_rnn", "num_epochs": s["num_epochs"], "steps_per_epoch": 100, "batch_size": 100,
              "seed": 1, "rollout_horizon": J.HORIZON, "rollout_n": max(s["eval_n"].values()), **s["extra"]}
    # 학습 시드는 지문에 넣지 않아 시드별 노트북의 지문이 같다
    fp = train_eval.fingerprint(sets, {**config, "mode": mode}, plan["dataset"]["sha256"])
    return {"fingerprint": fp, "run_id": plan["run_id"], "dataset": plan["dataset"], "config": config,
            "order": J.SETS, "sets": sets}


# 받다가 끊긴 파일이 그대로 쓰이지 않도록 계획의 sha256과 맞을 때까지 다시 받는다 (2026-12-05 Square 첫 대화형 실행에서 123 MB 중 26 MB만 받아짐)
DOWNLOAD = """
# 4. 데이터 다운로드 (계획에 적힌 데이터셋). 계획의 파일과 다르면 지우고 다시 받는다
import hashlib
os.environ['MUJOCO_GL'] = 'egl'   # 화면 없는 서버용 렌더링 설정
os.makedirs(f'{WORK}/data', exist_ok=True)
DATA = f"{WORK}/data/{PLAN['dataset']}.hdf5"
URL = f'https://huggingface.co/datasets/robomimic/robomimic_datasets/resolve/main/{PLAN["hf_path"]}?download=true'

def file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()

for attempt in range(1, 4):
    if not os.path.exists(DATA):
        !wget -q -O {DATA} '{URL}'
    if os.path.exists(DATA) and file_sha256(DATA) == DATA_SHA:
        break
    print('[주의] 데이터 파일이 계획과 다릅니다 (받다가 끊겼을 수 있음). 지우고 다시 받습니다. 시도', attempt)
    if os.path.exists(DATA):
        os.remove(DATA)
else:
    raise RuntimeError('데이터를 세 번 받았지만 계획의 파일과 같지 않습니다. Internet 설정을 확인하세요')
print('[결과] 데이터 확인', os.path.getsize(DATA), '바이트')
"""


def build_one(plan: dict, mode: str, s: dict) -> dict:
    body = make_plan(plan, mode, s)
    result_mode = "b1_main" if mode == "b1" else mode
    out_name = f"results_{result_mode}{s['tag']}_{body['fingerprint']}.json"
    base = {c["id"]: "".join(c["source"]) for c in json.loads(BASE.read_text(encoding="utf-8"))["cells"]}
    functions = _swap(base["s6"], "EVAL_SEED = 12345", f"EVAL_SEED = {s['eval_seed']}")
    start = functions.index("    rows = {}\n    for ep in eval_epochs:")
    end = functions.index("    return train_sec, rows") + len("    return train_sec, rows")
    functions = functions[:start] + PARTIAL + functions[end:]
    run = _swap(base["s7"], OUT_LINE, 'OUT = f"{OUTDIR}/results_{MODE}{TAG}_{PLAN[\'fp\']}.json"')
    intro = {"cell_type": "markdown", "id": "intro", "metadata": {}, "source": [
        f"# {result_mode}{s['tag']} ({s['dataset']})\n", "\n",
        "- 규칙: 저장소 `specs/01_baseline/judgement_rules.md`\n",
        "- 세션 설정: GPU T4, Internet on. 실행은 Save Version -> Save & Run All (창을 닫아도 계속 돈다). 대기가 길면 편집 화면의 Run All\n",
        f"- 결과: `/kaggle/working/stage2/{out_name}` (버전의 Output에서 내려받는다)\n"]}
    setup = f"""
# 3. 학습 계획 + 설정 (build_stage2_notebooks.py가 만든 값. 손으로 고치지 않는다)
MODE = '{result_mode}'
TAG = '{s['tag']}'
PLAN_B64 = '{train_eval.compact_plan(body)}'
DATA_SHA = '{body['dataset']['sha256']}'
import json, base64, zlib, os
PLAN = json.loads(zlib.decompress(base64.b64decode(PLAN_B64)))
SETS = {{k: [f'demo_{{i}}' for i in v] for k, v in PLAN['sets'].items()}}
OUTDIR = '/kaggle/working/stage2'
CKPT = f'{{OUTDIR}}/ckpt_{{PLAN["fp"]}}'
os.makedirs(CKPT, exist_ok=True)
JOBS = {s['jobs']}
EVAL_N = {s['eval_n']}
print('[결과] 지문', PLAN['fp'], '| 모드', MODE + TAG, '| 실행', len(JOBS), JOBS)
print('[결과] 설정', PLAN['config'], '| 시험', EVAL_N, '| 위치 난수', {s['eval_seed']})
import subprocess
print('[결과] robomimic 커밋', subprocess.run(['git', '-C', f'{{WORK}}/src/robomimic', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip())
"""
    cells = [intro, _code("s1", base["s1"]), _code("s2", install_cell(base["s2"])), _code("s3", setup),
             _code("s4", DOWNLOAD), _code("s5", base["s5"]), _code("s6", functions), _code("s6b", PREFLIGHT),
             _code("s7", run)]
    meta = json.loads(BASE.read_text(encoding="utf-8"))["metadata"]
    return {"cells": cells, "metadata": meta, "nbformat": 4, "nbformat_minor": 5}


def build(plan: dict, mode: str, epoch: int | None = None) -> dict[str, dict]:
    """파일 이름 -> 노트북."""
    stem = {"b1": "10_b1_square", "b2_pilot": "11_b2_lift_pilot", "b2_main": "11_b2_lift_main"}
    return {f"{stem[mode]}{s['tag']}.ipynb": build_one(plan, mode, s) for s in settings(mode, epoch)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("mode", choices=["b1", "b2_pilot", "b2_main"])
    p.add_argument("plan", type=Path)
    p.add_argument("--epoch", type=int, help="b2_main: 파일럿으로 고른 E")
    a = p.parse_args()
    for name, nb in build(json.loads(a.plan.read_text(encoding="utf-8")), a.mode, a.epoch).items():
        out = BASE.parent / name
        out.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
        print("written", out)


if __name__ == "__main__":
    main()
