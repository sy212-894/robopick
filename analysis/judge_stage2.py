"""2단계 B1(Square)·B2(Lift)의 학습 길이 선택과 판정. 규칙: specs/01_baseline/judgement_rules.md.

결과를 보기 전에 커밋한다. 사용 (curation-agent 폴더, conda env curation):
  python analysis/judge_stage2.py pick  <B2 파일럿 결과 json>
  python analysis/judge_stage2.py judge b1 <시드별 결과 json 3개>
  python analysis/judge_stage2.py judge b2 <시드별 결과 json 3개>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from curation_tools import train_eval  # noqa: E402

SETS = ["curated_150", "random_150", "train"]
SEEDS = [1, 2, 3]
EVAL_N, EVAL_SEED, HORIZON = 100, 12395, 500
PILOT_EPOCHS, PILOT_N, PILOT_SEED, PILOT_PASS = [40, 80, 120, 160, 200], 20, 99000, 0.5
CEILING = 0.95   # B2: 무작위가 이 이상이면 성공 기준 1은 구분 불가
EXPERIMENTS = {"b1": {"dataset": "square_mh", "epoch": 600}, "b2": {"dataset": "lift_mh", "epoch": None}}


def pick_epoch(pilot: dict) -> int | None:
    """train 성공률이 처음 50% 이상이 된 epoch. 없으면 None (200 epoch 이후를 새로 정해 규칙에 덧붙인다)."""
    if pilot["mode"] != "b2_pilot" or pilot["eval_seed"] != PILOT_SEED or pilot["config"]["rollout_horizon"] != HORIZON:
        raise ValueError("B2 파일럿 결과 파일이 아니다")
    run = pilot["runs"]["train|seed1"]
    for ep in PILOT_EPOCHS:
        r = run["by_epoch"][str(ep)]
        if r["rollouts"] != PILOT_N:
            raise ValueError(f"{ep} epoch의 시험 수가 {PILOT_N}이 아니다")
        if r["success"] / r["rollouts"] >= PILOT_PASS:
            return ep
    return None


def merge(experiment: str, docs: list[dict]) -> dict:
    """시드별 결과 파일을 하나로 합친다. 지문, 설정, 시험 위치가 다르면 거절한다."""
    spec = EXPERIMENTS[experiment]
    first = docs[0]
    if any(d["mode"] != f"{experiment}_main" or d["dataset"] != spec["dataset"] for d in docs):
        raise ValueError(f"{experiment} 본 실험의 결과 파일이 아니다")
    epoch = spec["epoch"] or first["config"]["judge_epoch"]
    runs: dict = {}
    for d in docs:
        if d["fingerprint"] != first["fingerprint"] or d["config"] != first["config"]:
            raise ValueError("결과 파일의 지문이나 설정이 서로 다르다")
        if d["eval_seed"] != EVAL_SEED or d["config"]["rollout_horizon"] != HORIZON:
            raise ValueError("시험 위치나 시험 길이가 규칙과 다르다")
        for key, r in d["runs"].items():
            if key in runs:
                raise ValueError(f"같은 실행이 두 번 있다: {key}")
            row = r["by_epoch"][str(epoch)]
            if len(row["outcomes"]) != EVAL_N or sum(row["outcomes"]) != row["success"]:
                raise ValueError(f"{key}의 시험별 결과가 {EVAL_N}회와 맞지 않는다")
            runs[key] = {"set": r["set"], "seed": r["seed"], "success": row["success"], "outcomes": row["outcomes"]}
    return {"fingerprint": first["fingerprint"], "dataset": spec["dataset"], "epoch": epoch, "runs": runs}


def judge(experiment: str, docs: list[dict]) -> dict:
    doc = merge(experiment, docs)
    pooled = {}
    for s in SETS:
        rs = [r for r in doc["runs"].values() if r["set"] == s]
        if rs:
            k, n = sum(r["success"] for r in rs), sum(len(r["outcomes"]) for r in rs)
            pooled[s] = {"success": k, "rollouts": n, "rate": round(k / n, 4), "ci95": list(train_eval.wilson(k, n))}
    out = {"experiment": experiment, "dataset": doc["dataset"], "epoch": doc["epoch"], "fingerprint": doc["fingerprint"],
           "eval_seed": EVAL_SEED, "horizon": HORIZON, "pooled": pooled,
           "per_run": {k: f"{r['success']}/{EVAL_N}" for k, r in sorted(doc["runs"].items())}}
    missing = [f"{s}|seed{i}" for s in SETS for i in SEEDS if f"{s}|seed{i}" not in doc["runs"]]
    if missing:
        return {**out, "status": "판정 전", "missing": missing}
    if pooled["train"]["rate"] < train_eval.MIN_TRAIN_SUCCESS:
        return {**out, "status": "판정 안 함", "reason": "전체 데이터 성공률이 20% 미만 (학습 설정 문제)"}
    report = train_eval.paired_report(doc)
    gain, drop = report["gain_vs_random"], report["drop_vs_full"]
    if experiment == "b2" and pooled["random_150"]["rate"] >= CEILING:
        gain = {**gain, "verdict": "구분 불가", "note": "천장: 무작위가 95% 이상이라 더 오를 여지가 5%p 미만"}
    c1 = gain["verdict"] if gain["verdict"] != "차이 있음 (높음)" else "차이 있음 (선별이 높음)"
    c2 = "하락 5%p 이내 확인" if drop["confirmed"] else "구분 불가"
    return {**out, "status": "판정", "criterion1": {**gain, "result": c1, "target_met": gain["diff"] >= train_eval.TARGET_GAIN},
            "criterion2": {**drop, "result": c2}}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("command", choices=["pick", "judge"])
    p.add_argument("args", nargs="+")
    a = p.parse_args()

    def load(path: str) -> dict:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))

    if a.command == "pick":
        e = pick_epoch(load(a.args[0]))
        print(f"E = {e}" if e else "E 없음: 200 epoch 이후를 새로 정해 judgement_rules.md에 덧붙인다")
        return
    print(json.dumps(judge(a.args[0], [load(x) for x in a.args[1:]]), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
