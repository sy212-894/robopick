"""Square 시험 길이 진단 노트북 생성 (specs/01_baseline/judgement_rules.md "시험 길이(step 제한) 진단").

B1b 파일럿이 저장한 모델을 다시 학습하지 않고 최대 500 step으로 시험해, 성공한 step을 기록한다.
Kaggle에서는 파일럿 노트북의 Output을 입력(kernel_sources)으로 붙여 실행한다.

사용 (curation-agent 폴더, conda env curation):
  python kaggle/build_square_horizon_notebook.py <파일럿 결과 json>
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_square_long_notebook import BASE, PILOT, _code, install_cell  # noqa: E402

HORIZON, OLD_HORIZON = 500, 400
EPOCHS = PILOT["eval_epochs"]

FUNCTIONS = """
# 4. 시험 함수: 파일럿과 같은 난수. 달라진 것은 최대 step과, 성공한 step을 기록하는 것뿐이다
import glob, json, os, time, torch, numpy as np
import robomimic.utils.file_utils as FileUtils
DEV = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

def find_ckpt(set_name, ep):
    hit = sorted(glob.glob(f'{INPUT}/**/ckpt_{PILOT_FP}/{set_name}_s{SEED}/model_epoch_{ep}.pth', recursive=True))
    assert hit, f'파일럿 모델이 입력에 없다: {set_name} {ep}'
    return hit[0]

def evaluate(ckpt, n, horizon):
    policy, ckpt_dict = FileUtils.policy_from_checkpoint(ckpt_path=ckpt, device=DEV, verbose=False)
    env, _ = FileUtils.env_from_checkpoint(ckpt_dict=ckpt_dict, render=False, render_offscreen=False, verbose=False)
    steps = []
    for i in range(n):
        np.random.seed(EVAL_SEED + i)
        torch.manual_seed(EVAL_SEED + i)
        policy.start_episode()
        obs = env.reset()
        hit = None
        for t in range(horizon):
            obs, r, done, _ = env.step(policy(ob=obs))
            if env.is_success()['task']:
                hit = t + 1
                break
        steps.append(hit)
    return steps

def counts(steps, old):
    at_old = [int(s is not None and s <= OLD_HORIZON) for s in steps]
    return {'success_400': sum(at_old), 'success_500': sum(s is not None for s in steps), 'rollouts': len(steps),
            'success_step': steps, 'pilot_success': sum(old), 'matched_400': sum(a == b for a, b in zip(at_old, old))}

# 시작 전에 모델 10개가 모두 있는지 확인한다 (하나라도 없으면 긴 시험 전에 멈춘다)
CKPTS = {(s, e): find_ckpt(s, e) for s in SETS for e in EPOCHS}
print('[결과] 파일럿 모델', len(CKPTS), '개 확인, 장치', DEV, flush=True)
"""

PREFLIGHT = """
# 5. 사전 점검: 모델 하나를 불러 20 step만 시험한다
t0 = time.time()
evaluate(CKPTS[(SETS[0], EPOCHS[0])], 1, 20)
print('[결과] 사전 점검 통과', round(time.time() - t0), '초', flush=True)
"""

RUN = """
# 6. 시험. 모델 하나가 끝날 때마다 결과 파일에 저장한다
doc = {'mode': 'horizon', 'pilot_fingerprint': PILOT_FP, 'dataset': 'square_mh', 'horizon': HORIZON, 'old_horizon': OLD_HORIZON,
       'eval_seed': EVAL_SEED, 'train_seed': SEED, 'gpu': torch.cuda.get_device_name(0) if torch.cuda.is_available() else None, 'runs': {}}
for (name, ep), ckpt in CKPTS.items():
    t1 = time.time()
    row = counts(evaluate(ckpt, N, HORIZON), PILOT_OUTCOMES[f'{name}|{ep}'])
    row['eval_sec'] = round(time.time() - t1)
    doc['runs'][f'{name}|{ep}'] = row
    json.dump(doc, open(OUT, 'w'), ensure_ascii=False, indent=1)
    print(f"[시험] {name} {ep}: 400 step {row['success_400']}/{N}, 500 step {row['success_500']}/{N}, 파일럿 {row['pilot_success']}/{N}, 시험별 일치 {row['matched_400']}/{N}", flush=True)
for name in SETS:
    rows = [doc['runs'][f'{name}|{e}'] for e in EPOCHS]
    total = sum(r['rollouts'] for r in rows)
    a, b = sum(r['success_400'] for r in rows), sum(r['success_500'] for r in rows)
    print(f"[결과] {name} 합계: 400 step {a}/{total}, 500 step {b}/{total}, 차이 {100 * (b - a) / total:+.1f}%p", flush=True)
print('[결과] 완료 →', OUT)
"""


def pilot_outcomes(pilot: dict) -> dict:
    out = {}
    for run in pilot["runs"].values():
        for ep in EPOCHS:
            out[f"{run['set']}|{ep}"] = run["by_epoch"][str(ep)]["outcomes"]
    return out


def build(pilot: dict) -> dict:
    if pilot["mode"] != "pilot" or pilot["config"]["rollout_horizon"] != OLD_HORIZON:
        raise ValueError("B1b 파일럿 결과 파일이 아니다")
    base = {c["id"]: "".join(c["source"]) for c in json.loads(BASE.read_text(encoding="utf-8"))["cells"]}
    fp = pilot["fingerprint"]
    intro = {"cell_type": "markdown", "id": "intro", "metadata": {}, "source": [
        "# Square 시험 길이 진단 (400 step 대 500 step)\n", "\n",
        "- 규칙: 저장소 `specs/01_baseline/judgement_rules.md`의 \"시험 길이(step 제한) 진단\". 판정에 쓰지 않는다\n",
        f"- 입력: B1b 파일럿 노트북(지문 {fp})의 Output. 새로 학습하지 않는다\n",
        f"- 결과: `/kaggle/working/square_h500/results_horizon_{fp}.json`\n"]}
    setup = f"""
# 3. 설정 (build_square_horizon_notebook.py가 만든 값. 손으로 고치지 않는다)
import os
INPUT = '/kaggle/input'
PILOT_FP = '{fp}'
SETS = {PILOT['sets']}
EPOCHS = {EPOCHS}
SEED, EVAL_SEED, N = {PILOT['seed']}, {PILOT['eval_seed']}, {PILOT['eval_n']}
HORIZON, OLD_HORIZON = {HORIZON}, {OLD_HORIZON}
PILOT_OUTCOMES = {pilot_outcomes(pilot)}
os.makedirs('/kaggle/working/square_h500', exist_ok=True)
OUT = f'/kaggle/working/square_h500/results_horizon_{{PILOT_FP}}.json'
import subprocess
print('[결과] robomimic 커밋', subprocess.run(['git', '-C', f'{{WORK}}/src/robomimic', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip())
"""
    cells = [intro, _code("s1", base["s1"]), _code("s2", install_cell(base["s2"])), _code("s3", setup),
             _code("s4", FUNCTIONS), _code("s5", PREFLIGHT), _code("s6", RUN)]
    meta = json.loads(BASE.read_text(encoding="utf-8"))["metadata"]
    return {"cells": cells, "metadata": meta, "nbformat": 4, "nbformat_minor": 5}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("pilot", type=Path)
    a = p.parse_args()
    nb = build(json.loads(a.pilot.read_text(encoding="utf-8")))
    out = BASE.parent / "08_square_horizon_check.ipynb"
    out.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
    print("written", out)


if __name__ == "__main__":
    main()
