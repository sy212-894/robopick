"""train_evaluate: 학습 계획을 만들고(prepare), 코랩 학습 결과를 모아 비교한다(collect).

학습 자체는 코랩(colab/01_train_eval.ipynb)에서 돈다. 몇 시간이 걸려서 대화와 분리했다 (7주차 설계 2-6).
- prepare: 묶음별 시범 번호와 학습 설정을 plan.json으로 저장. 같은 묶음·설정이면 같은 지문(fingerprint)
- collect: results.json을 읽어 비교표와 1주차 성공 기준 판정을 만든다. 판정은 코드가 한다 (LLM 아님)
  같은 지문의 결과가 이미 있으면 다시 학습하지 않고 재사용한다 (재사용했다는 사실과 실행 시각을 함께 돌려준다)
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
from pathlib import Path

RESULTS_STORE = Path("C:/curation-data/results_store")  # 지문별 학습 결과 (재사용용)
HF_REPO = "robomimic/robomimic_datasets"
DATASETS = {  # 데이터셋 이름 → Hugging Face 경로 (노트북이 이 경로로 내려받는다)
    "can_mh": {"hf_repo": HF_REPO, "hf_path": "v1.5/can/mh/low_dim_v15.hdf5"},
    "square_mh": {"hf_repo": HF_REPO, "hf_path": "v1.5/square/mh/low_dim_v15.hdf5"},
}
# 파일럿(5-4, 2026-10-11) 결과로 확정: BC는 전체 데이터로도 20% 안팎(바닥), BC-RNN은 400 epoch에서 전체 10/10, 무작위 150 8/10.
# 200 epoch 시점 차이가 가장 커서(7/10 vs 3/10) 학습 속도 비교용 중간 평가를 둔다. LLM이 바꾸지 못하도록 도구 인자로 받지 않는다
TRAIN_CONFIG = {"algo": "bc_rnn", "num_epochs": 400, "steps_per_epoch": 100, "batch_size": 100,
                "seed": 1, "rollout_n": 50, "rollout_horizon": 400, "early_eval_epoch": 200, "early_eval_n": 30}
# Square 파일럿(6-4, 2026-10-12): 전체·무작위 모두 300 epoch까지 0/10, 400 epoch에서 5/10으로 막 학습되기 시작.
# 400 epoch는 학습이 덜 된 상태라 600 epoch로 늘리고, 200 epoch는 모두 0%라 중간 평가를 400 epoch로 옮긴다
TRAIN_CONFIGS = {"can_mh": TRAIN_CONFIG,
                 "square_mh": dict(TRAIN_CONFIG, num_epochs=600, early_eval_epoch=400)}
MINUTES_PER_SET = 22  # 본 실험 측정(2026-10-12, T4): BC-RNN 학습 약 10분 + 평가(30회 + 50회) 약 12분
# Square: 파일럿 측정(400 epoch 학습 8분, 평가 1회 약 11초)으로 600 epoch 학습 12분 + 평가(30회 + 50회) 15분
MINUTES_BY_DATASET = {"can_mh": MINUTES_PER_SET, "square_mh": 27}
NOTEBOOKS = {"can_mh": "colab/01_train_eval.ipynb", "square_mh": "kaggle/03_square.ipynb"}
TARGET_GAIN = 0.05     # 1주차: 같은 개수 무작위보다 +5%p
MAX_DROP = 0.05        # 1주차: 전체 데이터 대비 하락 5%p 이내
MIN_TRAIN_SUCCESS = 0.2  # 전체 데이터 기준선이 이보다 낮으면 판정 불가 (학습 자체가 실패)


def _order(names: list[str]) -> list[str]:
    """중요한 묶음부터 학습하도록 순서를 정한다 (세션이 끊겨도 핵심 비교가 먼저 남게)."""
    def key(n: str) -> int:
        if n.startswith("curated"):
            return 0
        if n == "random_frames":
            return 3
        if n.startswith("random_"):
            return 1
        if n.startswith("stratified"):
            return 2
        return 4 if n == "train" else 5
    return sorted(names, key=key)


def compact_plan(plan: dict) -> str:
    """코랩 셀에 붙여 넣을 한 줄 문자열 (zlib + base64). 시범 이름은 번호만 남긴다."""
    import base64
    import zlib
    body = {"fp": plan["fingerprint"], "run_id": plan["run_id"], "dataset": plan["dataset"]["name"],
            "hf_path": plan["dataset"]["hf_path"], "config": plan["config"], "order": plan["order"],
            "sets": {k: [int(i.split("_")[1]) for i in v] for k, v in plan["sets"].items()}}
    return base64.b64encode(zlib.compress(json.dumps(body, separators=(",", ":")).encode(), 9)).decode()


def fingerprint(sets: dict[str, list[str]], config: dict, data_sha: str) -> str:
    body = json.dumps({"sets": {k: sorted(v) for k, v in sorted(sets.items())}, "config": config, "data": data_sha},
                      sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()[:16]


def prepare(run_dir: Path, runs_root: Path, config: dict | None = None) -> dict:
    sel = json.loads((run_dir / "selection.json").read_text(encoding="utf-8"))
    analysis = json.loads((runs_root / sel["analysis_run_id"] / "analysis.json").read_text(encoding="utf-8"))
    name = analysis["dataset"].get("name", "can_mh")
    info = DATASETS.get(name) or _catalog_source(name)
    # 파일럿으로 설정을 정한 데이터(Can, Square)가 아니면 Can 설정을 그대로 쓰고, 그 사실을 결과에 적는다
    config = dict(config or TRAIN_CONFIGS.get(name, TRAIN_CONFIG))
    sets = {name: s["ids"] for name, s in sel["sets"].items()}
    sets["train"] = sorted((d["id"] for d in analysis["demos"] if d.get("split") == "train"),
                           key=lambda s: int(s.split("_")[1]))
    fp = fingerprint(sets, config, analysis["dataset"]["sha256"])
    plan = {"run_id": sel["run_id"], "analysis_run_id": sel["analysis_run_id"], "fingerprint": fp,
            "created_at": dt.datetime.now().isoformat(timespec="seconds"),
            "dataset": {"name": name, **info, "sha256": analysis["dataset"]["sha256"]},
            "config": config, "order": _order(list(sets)), "sets": sets}
    if sel.get("custom_weights"):  # 가중치를 바꾼 선별은 키트와 판정에서도 '근거 없음'
        plan["weights"] = list(sel["weights"].values())
    out = run_dir / "plan"
    out.mkdir(exist_ok=True)
    (out / "plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    (out / "plan_b64.txt").write_text(compact_plan(plan), encoding="ascii")
    return {"run_id": sel["run_id"], "dataset": name, "fingerprint": fp, "status": "prepared",
            "n_sets": len(sets), "order": plan["order"],
            "sets": {k: len(v) for k, v in sets.items()},
            "config": config, "est_minutes": len(sets) * MINUTES_BY_DATASET.get(name, MINUTES_PER_SET),
            "notebook": NOTEBOOKS.get(name),
            "config_note": None if name in TRAIN_CONFIGS else "파일럿으로 학습 설정을 정하지 않은 데이터라 Can 설정을 그대로 썼다",
            "already_trained": (RESULTS_STORE / f"{fp}.json").exists()}


def _catalog_source(name: str) -> dict:
    """목록(catalog.json)에 있는 데이터는 내려받을 경로를, 사용자 파일은 경로 없음(학습 키트의 데이터 파일을 쓴다)."""
    from curation_tools.suggest import load_catalog
    hit = next((d for d in load_catalog()["datasets"] if d["id"] == name), None)
    return {"hf_repo": HF_REPO if hit else None, "hf_path": hit["hf_path"] if hit else None}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """성공률 95% 신뢰구간 (윌슨 방법, 0%나 100% 근처에서도 안정적)."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)


def diff(a: dict, b: dict, z: float = 1.96) -> dict:
    """a - b 성공률 차이와 95% 신뢰구간 (정규 근사), 3단계 판정."""
    pa, pb = a["success"] / a["rollouts"], b["success"] / b["rollouts"]
    se = math.sqrt(pa * (1 - pa) / a["rollouts"] + pb * (1 - pb) / b["rollouts"])
    d = pa - pb
    lo, hi = d - z * se, d + z * se
    verdict = "차이 있음 (높음)" if lo > 0 else ("더 나쁨" if hi < 0 else "구분 불가")
    return {"diff": round(d, 4), "ci95": [round(lo, 4), round(hi, 4)], "verdict": verdict}


def _early(r: dict, config: dict) -> dict | None:
    """중간 평가(학습 속도) 결과. 없으면 None."""
    ep = config.get("early_eval_epoch")
    return (r.get("by_epoch") or {}).get(str(ep)) if ep else None


def runs_by_set(results: dict, seeds: dict | None = None) -> dict[str, list[dict]]:
    """묶음별 학습 결과 목록. 시드 1(results.json)과 추가 시드(results_seeds.json의 runs)를 합친다.
    Square처럼 처음부터 모든 시드를 한 파일의 runs에 담은 결과(sets 없음)도 읽는다."""
    base_seed = results.get("config", {}).get("seed", 1)
    out: dict[str, list[dict]] = {k: [{**v, "seed": base_seed}] for k, v in results.get("sets", {}).items()}
    for r in list(results.get("runs", {}).values()) + list((seeds or {}).get("runs", {}).values()):
        if all(x["seed"] != r["seed"] for x in out.get(r["set"], [])):
            out.setdefault(r["set"], []).append(r)
    return {k: sorted(v, key=lambda x: x["seed"]) for k, v in out.items()}


def _pool(runs: list[dict], early_epoch: int | None = None) -> dict | None:
    """여러 시드의 롤아웃을 합친다. early_epoch를 주면 그 epoch의 중간 평가를 합친다."""
    rows = [(r.get("by_epoch") or {}).get(str(early_epoch)) for r in runs] if early_epoch else runs
    if not rows or any(x is None for x in rows):
        return None
    return {"success": sum(x["success"] for x in rows), "rollouts": sum(x["rollouts"] for x in rows),
            "per_seed": {r["seed"]: x["success"] / x["rollouts"] for r, x in zip(runs, rows)}}


def diff_runs(a: dict, b: dict) -> dict:
    """a - b 비교. 롤아웃을 합친 차이의 95% 신뢰구간에 더해, 시드가 여러 개면 시드마다 차이를 본다.
    시드 여러 개일 때 "차이 있음"은 신뢰구간이 0을 넘고 같은 시드끼리 비교해 모든 시드에서 같은 방향일 때만이다
    (롤아웃 신뢰구간에는 시드 사이 흔들림이 빠져 있어서, 한 시드에서만 크게 이긴 경우를 걸러낸다)."""
    d = diff(a, b)
    common = sorted(set(a["per_seed"]) & set(b["per_seed"]))
    d["n_seeds"] = len(common)
    if len(common) >= 2:
        per = [round(a["per_seed"][s] - b["per_seed"][s], 4) for s in common]
        d["per_seed_diff"] = dict(zip(common, per))
        if d["verdict"] == "차이 있음 (높음)" and not all(x > 0 for x in per):
            d["verdict"], d["note"] = "구분 불가", "신뢰구간은 0보다 크지만 시드마다 방향이 다름"
        if d["verdict"] == "더 나쁨" and not all(x < 0 for x in per):
            d["verdict"], d["note"] = "구분 불가", "신뢰구간은 0보다 작지만 시드마다 방향이 다름"
    return d


def compare(plan: dict, results: dict, seeds: dict | None = None) -> dict:
    runs = runs_by_set(results, seeds)
    ep = plan["config"].get("early_eval_epoch")
    pooled = {k: _pool(v) for k, v in runs.items()}
    early = {k: _pool(v, ep) for k, v in runs.items()} if ep else {}
    table = []
    for name in plan["order"]:
        row = {"set": name, "n_demos": len(plan["sets"][name])}
        if name in runs:
            p, rs = pooled[name], runs[name]
            rates = [r["success"] / r["rollouts"] for r in rs]
            row.update({"n_seeds": len(rs), "success": p["success"], "rollouts": p["rollouts"],
                        "success_rate": round(p["success"] / p["rollouts"], 4),
                        "ci95": wilson(p["success"], p["rollouts"]),
                        "per_seed": [{"seed": r["seed"], "success": r["success"], "rollouts": r["rollouts"]} for r in rs],
                        "train_min": round(sum(r.get("train_sec", 0) for r in rs) / len(rs) / 60, 1)})
            if len(rs) > 1:
                row["seed_range"] = [round(min(rates), 4), round(max(rates), 4)]
            if early.get(name):
                e = early[name]
                row["early"] = {"epoch": ep, "success": e["success"], "rollouts": e["rollouts"],
                                "success_rate": round(e["success"] / e["rollouts"], 4)}
        else:
            row["status"] = "결과 없음"
        table.append(row)
    cur = next((n for n in runs if n.startswith("curated")), None)
    rnd = next((n for n in runs if n.startswith("random_") and n != "random_frames"), None)
    strat = next((n for n in runs if n.startswith("stratified")), None)
    judge = {}
    train = pooled.get("train")
    if train and train["success"] / train["rollouts"] < MIN_TRAIN_SUCCESS:
        judge["validity"] = f"판정 불가: 전체 데이터 기준선 성공률이 {MIN_TRAIN_SUCCESS:.0%} 미만 (학습 설정 문제)"
    if cur and rnd:
        d = diff_runs(pooled[cur], pooled[rnd])
        judge["gain_vs_random"] = {**d, "target": TARGET_GAIN, "meets_target_point": d["diff"] >= TARGET_GAIN,
                                   "question": f"{cur}가 {rnd}보다 {TARGET_GAIN:.0%}p 이상 높은가"}
    if cur and train:
        d = diff_runs(train, pooled[cur])
        judge["drop_vs_full"] = {**d, "target": MAX_DROP, "meets_target_point": d["diff"] <= MAX_DROP,
                                 "confirmed": d["ci95"][1] <= MAX_DROP,
                                 "question": f"전체 대비 {cur}의 하락이 {MAX_DROP:.0%}p 이내인가"}
    if strat and rnd:
        judge["effect_allocation"] = {**diff_runs(pooled[strat], pooled[rnd]), "question": "칸별 배분의 효과 (조건별 균등 - 무작위)"}
    if cur and strat:
        judge["effect_quality"] = {**diff_runs(pooled[cur], pooled[strat]), "question": "품질 점수의 효과 (선별 - 조건별 균등)"}
    if cur and rnd and early.get(cur) and early.get(rnd):
        judge["early_gain_vs_random"] = {**diff_runs(early[cur], early[rnd]),
                                         "question": f"{ep} epoch 시점(학습 속도): {cur} - {rnd}"}
    if cur and "random_frames" in runs:
        judge["same_frames"] = {**diff_runs(pooled[cur], pooled["random_frames"]), "question": "같은 프레임 수에서 (선별 - 프레임 맞춘 무작위)"}
    # 시범별 성공/실패가 기록돼 있으면(Square 노트북) 같은 위치끼리 짝지은 판정을 함께 낸다
    doc = {"runs": {f"{k}|seed{r['seed']}": {**r, "set": k} for k, rs in runs.items() for r in rs}}
    final = plan["config"].get("num_epochs")
    for key, a, b, e, q in (("paired_gain_vs_random", cur, rnd, final, f"짝지은 비교: {cur} - {rnd}"),
                            ("paired_drop_vs_full", "train", cur, final, f"짝지은 비교: 전체 - {cur}"),
                            ("paired_early_gain_vs_random", cur, rnd, ep, f"짝지은 비교, {ep} epoch 시점(학습 속도): {cur} - {rnd}"),
                            # 6-5: Square에서 시점마다 성공률이 크게 흔들려(전체 47%→14%) 두 시점을 합친 비교를 보조로 더한다.
                            # 시드 1 결과를 본 뒤 추가한 판정이라 주 판정(최종 epoch)은 바꾸지 않는다
                            ("paired_both_gain_vs_random", cur, rnd, (ep, final) if ep and final else None, f"짝지은 비교, {ep}·{final} epoch 합침: {cur} - {rnd}"),
                            ("paired_both_drop_vs_full", "train", cur, (ep, final) if ep and final else None, f"짝지은 비교, {ep}·{final} epoch 합침: 전체 - {cur}")):
        if a and b and e and _has_outcomes(doc, a, e) and _has_outcomes(doc, b, e):
            judge[key] = {**paired_diff(doc, a, b, epoch=e), "question": q}
    n = sorted({len(v) for v in runs.values()})
    if n == [1]:
        label = "예비 결과 (시드 1개, 롤아웃 기준 95% 신뢰구간)"
    elif len(n) == 1:
        label = f"시드 {n[0]}개 (롤아웃을 합친 95% 신뢰구간 + 모든 시드에서 같은 방향일 때만 차이 있음)"
    else:
        label = f"묶음마다 시드 수가 다름 ({n[0]}~{n[-1]}개, 판정별 n_seeds 확인). 시드 1개인 비교는 예비 결과"
    return {"table": table, "judgement": judge, "label": label}


def collect(run_dir: Path) -> dict:
    plan_path = run_dir / "plan" / "plan.json"
    if not plan_path.exists():
        raise ValueError("학습 계획(plan.json)이 없다. 먼저 prepare를 실행해야 한다")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    own = run_dir / "results" / "results.json"
    stored = RESULTS_STORE / f"{plan['fingerprint']}.json"
    if own.exists():
        results, reused = json.loads(own.read_text(encoding="utf-8")), False
    elif stored.exists():
        results, reused = json.loads(stored.read_text(encoding="utf-8")), True
    else:
        return {"run_id": plan["run_id"], "fingerprint": plan["fingerprint"], "status": "not_trained",
                "detail": "아직 학습 결과가 없다 (코랩 노트북 실행 필요)"}
    if results.get("fingerprint") != plan["fingerprint"]:
        raise ValueError("결과 파일의 지문이 학습 계획과 다르다")
    present = set(results.get("sets", {})) | {r["set"] for r in results.get("runs", {}).values()}
    unknown = present - set(plan["sets"])
    if unknown:
        raise ValueError(f"계획에 없는 묶음 결과: {sorted(unknown)}")
    seeds = None
    for f in (run_dir / "results" / "results_seeds.json", RESULTS_STORE / f"{plan['fingerprint']}_seeds.json"):
        if f.exists():
            seeds = json.loads(f.read_text(encoding="utf-8"))
            break
    if seeds and seeds.get("fingerprint") != plan["fingerprint"]:
        raise ValueError("추가 시드 결과의 지문이 학습 계획과 다르다")
    out = {"run_id": plan["run_id"], "fingerprint": plan["fingerprint"],
           "status": "complete" if present == set(plan["sets"]) else "partial",
           "reused": reused,
           "trained_at": results.get("finished_at") or results.get("created_at")
           or max((r.get("finished_at", "") for r in results.get("runs", {}).values()), default=None),
           "config": results.get("config", plan["config"]), **compare(plan, results, seeds)}
    if seeds:
        out["seeds_trained_at"] = max((r.get("finished_at", "") for r in seeds["runs"].values()), default=None)
    # 같은 위치끼리 짝지은 재평가(results_paired.json)가 있으면 그것이 주 판정이다 (5-10, 결과 보기 전에 정함).
    # 판정 맨 앞에 paired_* 로 넣어 Dify 보고와 웹 데모가 결과 페이지와 같은 판정을 쓰게 한다
    pdoc = _load_paired(run_dir, plan)
    if pdoc:
        rep = paired_report(pdoc)
        prim = {f"paired_{k}": {**rep[k], "primary": True} for k in PAIRED_KEYS if k in rep}
        out["judgement"] = {**prim, **{k: v for k, v in out["judgement"].items() if k not in prim}}
        rates: dict[str, dict] = {}
        for r in pdoc["runs"].values():
            a = rates.setdefault(r["set"], {"success": 0, "rollouts": 0, "seeds": 0})
            a["success"] += sum(r["outcomes"])
            a["rollouts"] += len(r["outcomes"])
            a["seeds"] += 1
        out["paired"] = {"label": rep["label"], "rates": rates}
    # 학습 시드를 늘린 추가 분석이 있으면 주 판정 뒤에 seeds_*로 붙인다 (주 판정은 그대로)
    sdoc = _load_paired_seeds(run_dir, plan)
    if sdoc:
        rep = seeds_report(sdoc)
        out["judgement"].update({k: v for k, v in rep.items() if k.startswith("seeds_")})
        out["seeds_extra"] = {"label": rep["label"]}
    if reused:
        out["note"] = "같은 선별 결과·설정으로 미리 실행한 학습 결과를 불러왔다"
    return out


def save_results(results_path: Path, runs_root: Path) -> Path:
    """코랩 RESULTS_JSON 파일을 해당 실행 폴더(results/results.json)와 지문 저장소에 함께 저장한다."""
    results = json.loads(Path(results_path).read_text(encoding="utf-8"))
    run_dir = runs_root / results["run_id"]
    plan = json.loads((run_dir / "plan" / "plan.json").read_text(encoding="utf-8"))
    if results.get("mode") != "main":
        raise ValueError("파일럿 결과는 비교표에 쓰지 않는다 (mode가 main이 아님)")
    if results["fingerprint"] != plan["fingerprint"]:
        raise ValueError("결과 지문이 학습 계획과 다르다")
    (run_dir / "results").mkdir(exist_ok=True)
    dst = run_dir / "results" / "results.json"
    dst.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    store_results(dst)
    return dst


def save_seed_results(seeds_path: Path, runs_root: Path) -> Path:
    """Kaggle 추가 시드 결과(results_seeds.json)를 실행 폴더와 지문 저장소에 저장한다.
    시드 1과 같은 학습 계획(지문)이어야 하고, 학습 설정은 시드만 달라야 한다."""
    seeds = json.loads(Path(seeds_path).read_text(encoding="utf-8"))
    run_dir = runs_root / seeds["run_id"]
    plan = json.loads((run_dir / "plan" / "plan.json").read_text(encoding="utf-8"))
    if seeds.get("mode") != "seeds":
        raise ValueError("시험 실행(smoke) 결과는 비교표에 쓰지 않는다 (mode가 seeds가 아님)")
    if seeds["fingerprint"] != plan["fingerprint"]:
        raise ValueError("추가 시드 결과의 지문이 학습 계획과 다르다")
    if {k: v for k, v in seeds["config"].items() if k != "seed"} != {k: v for k, v in plan["config"].items() if k != "seed"}:
        raise ValueError("추가 시드의 학습 설정이 계획과 다르다 (시드 외 설정은 같아야 함)")
    bad = [k for k, r in seeds["runs"].items() if r["set"] not in plan["sets"] or r["seed"] == plan["config"].get("seed", 1)]
    if bad:
        raise ValueError(f"계획에 없는 묶음이거나 시드 1과 겹치는 실행: {bad}")
    (run_dir / "results").mkdir(exist_ok=True)
    dst = run_dir / "results" / "results_seeds.json"
    body = json.dumps(seeds, ensure_ascii=False, indent=1)
    dst.write_text(body, encoding="utf-8")
    RESULTS_STORE.mkdir(parents=True, exist_ok=True)
    (RESULTS_STORE / f"{plan['fingerprint']}_seeds.json").write_text(body, encoding="utf-8")
    return dst


PAIRED_KEYS = ("gain_vs_random", "drop_vs_full", "effect_quality", "effect_allocation", "same_frames")


def _load_paired(run_dir: Path, plan: dict) -> dict | None:
    """실행 폴더 또는 지문 저장소의 짝지은 재평가 결과. 데모처럼 새 실행 폴더에서도 같은 계획이면 저장소에서 찾는다."""
    for f in (run_dir / "results" / "results_paired.json", RESULTS_STORE / f"{plan['fingerprint']}_paired.json"):
        if f.exists():
            doc = json.loads(f.read_text(encoding="utf-8-sig"))
            if doc.get("fingerprint") != plan["fingerprint"]:
                raise ValueError("짝지은 재평가 결과의 지문이 학습 계획과 다르다")
            return doc
    return None


def save_paired(paired_path: Path, runs_root: Path) -> Path:
    """Kaggle 짝지은 재평가 결과(results_paired.json)를 실행 폴더와 지문 저장소에 저장한다."""
    doc = json.loads(Path(paired_path).read_text(encoding="utf-8-sig"))
    run_dir = runs_root / doc["run_id"]
    plan = json.loads((run_dir / "plan" / "plan.json").read_text(encoding="utf-8"))
    if doc.get("mode") != "paired":
        raise ValueError("짝지은 재평가 결과가 아니다 (mode가 paired가 아님)")
    if doc.get("fingerprint") != plan["fingerprint"]:
        raise ValueError("짝지은 재평가 결과의 지문이 학습 계획과 다르다")
    if doc.get("policy_seed") != "EVAL_SEED+i":
        raise ValueError("행동 난수를 고정하지 않은 재평가는 짝지은 비교에 쓰지 않는다")
    bad = [k for k, r in doc["runs"].items() if r["set"] not in plan["sets"]]
    if bad:
        raise ValueError(f"계획에 없는 묶음: {bad}")
    if len({len(r["outcomes"]) for r in doc["runs"].values()}) != 1:
        raise ValueError("실행마다 시험 수가 다르다 (재평가가 끝나지 않은 파일)")
    body = json.dumps(doc, ensure_ascii=False, indent=1)
    (run_dir / "results").mkdir(exist_ok=True)
    dst = run_dir / "results" / "results_paired.json"
    dst.write_text(body, encoding="utf-8")
    RESULTS_STORE.mkdir(parents=True, exist_ok=True)
    (RESULTS_STORE / f"{plan['fingerprint']}_paired.json").write_text(body, encoding="utf-8")
    return dst


def store_results(results_path: Path) -> Path:
    """코랩에서 받은 results.json을 지문 저장소에 등록한다 (다음 대화에서 재사용)."""
    results = json.loads(Path(results_path).read_text(encoding="utf-8"))
    RESULTS_STORE.mkdir(parents=True, exist_ok=True)
    dst = RESULTS_STORE / f"{results['fingerprint']}.json"
    dst.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    return dst


def _outcomes(r: dict, epoch: int | tuple | None = None) -> list[int] | None:
    """한 실행의 시범별 성공(1)/실패(0). epoch를 주면 그 시점 평가, 없으면 run의 outcomes(짝 재평가 파일) 또는 마지막 epoch.
    epoch가 여러 개(tuple)면 시점별 결과를 이어 붙인다 (Square처럼 시점마다 성공률이 크게 흔들릴 때 한 시점의 운을 줄인다)."""
    if isinstance(epoch, tuple):
        parts = [_outcomes(r, e) for e in epoch]
        return None if any(p is None for p in parts) else [x for p in parts for x in p]
    if epoch is None and "outcomes" in r:
        return r["outcomes"]
    by = r.get("by_epoch") or {}
    if epoch is None and by:
        epoch = max(int(e) for e in by)
    return (by.get(str(epoch)) or {}).get("outcomes")


def _has_outcomes(doc: dict, name: str, epoch: int | tuple | None = None) -> bool:
    rs = [r for r in doc["runs"].values() if r["set"] == name]
    return bool(rs) and all(_outcomes(r, epoch) is not None for r in rs)


def paired_diff(doc: dict, a: str, b: str, z: float = 1.96, epoch: int | tuple | None = None) -> dict:
    """같은 평가 위치끼리 짝지은 a - b 비교 (results_paired.json).

    평가 시드가 고정이라 i번째 시범은 모든 묶음·시드에서 같은 캔 초기 위치다. 같은 시드의 같은 위치끼리
    성공(1)/실패(0) 차이를 모으면, 위치마다 다른 난이도가 상쇄돼 짝짓지 않은 비교보다 신뢰구간이 좁아진다.
    판정 규칙은 diff_runs와 같다: 신뢰구간이 0을 넘고, 시드가 2개 이상이면 모든 시드에서 같은 방향일 때만 "차이 있음".
    """
    runs = doc["runs"]
    seeds = sorted({r["seed"] for r in runs.values() if r["set"] == a} & {r["seed"] for r in runs.values() if r["set"] == b})
    if not seeds:
        raise ValueError(f"{a}와 {b}에 공통 시드가 없다")
    d, per, counts = [], {}, {"a_only": 0, "b_only": 0, "both": 0, "neither": 0}
    for s in seeds:
        oa, ob = _outcomes(runs[f"{a}|seed{s}"], epoch), _outcomes(runs[f"{b}|seed{s}"], epoch)
        if oa is None or ob is None:
            raise ValueError(f"시드 {s}에 {epoch or '최종'} epoch 시범별 결과가 없다")
        if len(oa) != len(ob):
            raise ValueError(f"시드 {s}의 평가 횟수가 다르다")
        diffs = [x - y for x, y in zip(oa, ob)]
        d += diffs
        per[s] = round(sum(diffs) / len(diffs), 4)
        for x, y in zip(oa, ob):
            counts["both" if x and y else "a_only" if x else "b_only" if y else "neither"] += 1
    n = len(d)
    m = sum(d) / n
    se = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1) / n) if n > 1 else 0.0
    lo, hi = m - z * se, m + z * se
    verdict = "차이 있음 (높음)" if lo > 0 else ("더 나쁨" if hi < 0 else "구분 불가")
    out = {"diff": round(m, 4), "ci95": [round(lo, 4), round(hi, 4)], "verdict": verdict, "n_pairs": n,
           "n_seeds": len(seeds), "per_seed_diff": per, "pairs": counts}
    if len(seeds) >= 2 and verdict != "구분 불가":
        same = all(v > 0 for v in per.values()) if m > 0 else all(v < 0 for v in per.values())
        if not same:
            out["verdict"], out["note"] = "구분 불가", "신뢰구간은 0을 넘지만 시드마다 방향이 다름"
    return out


def _meaning(d: dict, a: str, b: str) -> str:
    """판정을 a, b 이름으로 풀어 쓴다 ("더 나쁨"이 어느 쪽 이야기인지 헷갈리지 않게)."""
    if d["verdict"] == "차이 있음 (높음)":
        return f"{a} 쪽이 {b}보다 높음 ({d['diff'] * 100:+.1f}%p)"
    if d["verdict"] == "더 나쁨":
        return f"{a} 쪽이 {b}보다 낮음 ({d['diff'] * 100:+.1f}%p)"
    return f"{a}와 {b}를 구분할 수 없음"


def paired_report(doc: dict) -> dict:
    """짝지은 재평가 결과로 1주차 기준 두 비교를 다시 판정한다."""
    n = sorted({len(r["outcomes"]) for r in doc["runs"].values()})
    out = {"label": f"짝지은 비교 (같은 평가 위치 {'/'.join(map(str, n))}개, 시드 {len({r['seed'] for r in doc['runs'].values()})}개, {doc.get('epoch')} epoch)",
           "success": {k: f"{r['success']}/{len(r['outcomes'])}" for k, r in sorted(doc["runs"].items())}}
    present = {r["set"] for r in doc["runs"].values()}
    # 예산마다 묶음 이름이 다르다 (curated_150 / curated_135). 접두어로 찾는다
    cur = next((s for s in sorted(present) if s.startswith("curated")), None)
    rnd = next((s for s in sorted(present) if s.startswith("random_") and s != "random_frames"), None)
    strat = next((s for s in sorted(present) if s.startswith("stratified")), None)
    # (키, a, b, a 이름, b 이름, 질문). 묶음이 결과에 있을 때만 판정한다 (2026-10-12: 조건별 균등·프레임 맞춘 무작위 추가)
    for key, a, b, na, nb, q in (
            ("gain_vs_random", cur, rnd, "선별", "무작위", "선별 - 무작위 (1주차: +5%p 이상)"),
            ("drop_vs_full", "train", cur, "전체", "선별", "전체 - 선별 (1주차: 하락 5%p 이내)"),
            ("effect_quality", cur, strat, "선별", "조건별 균등", "품질 점수 효과 (선별 - 조건별 균등)"),
            ("effect_allocation", strat, rnd, "조건별 균등", "무작위", "칸별 배분 효과 (조건별 균등 - 무작위)"),
            ("same_frames", cur, "random_frames", "선별", "프레임 맞춘 무작위", "같은 프레임 수에서 (선별 - 프레임 맞춘 무작위)")):
        if a and b and a in present and b in present:
            d = paired_diff(doc, a, b)
            out[key] = {**d, "meaning": _meaning(d, na, nb), "question": q}
            if key == "drop_vs_full":
                # 1주차 기준은 "하락 5%p 이내". 신뢰구간 위쪽 끝(전체가 더 높은 쪽)이 5%p 이하이면 기준 확정.
                # 짝짓지 않은 비교(compare)의 confirmed와 같은 규칙이다 (5-2에서 정함)
                out[key].update({"target": MAX_DROP, "confirmed": d["ci95"][1] <= MAX_DROP})
    return out


# ---------- 추가 분석: 학습 시드를 늘린 짝지은 결과 (한계 1, 규칙은 결과 보기 전에 커밋 cfd710b) ----------
# 주 판정(시드 3개)은 바꾸지 않고, 시드를 합친 결과에 미리 정한 규칙으로 판정을 따로 붙인다.
# - 선별 - 무작위: 짝지은 비교의 신뢰구간(기존 계산)이 0보다 위 + 시드 5개 중 4개 이상에서 선별이 높음 (동점은 세지 않음)
# - 하락 기준: 시드+위치 부트스트랩 신뢰구간 위쪽 끝 ≤ 5%p
# 부트스트랩(1만 번)은 10초쯤 걸려서 저장할 때 한 번 계산해 파일(robust)에 넣고, collect는 읽기만 한다
SEEDS_MIN_HIGHER = 4


def _cur_rnd(doc: dict) -> tuple[str | None, str | None]:
    present = {r["set"] for r in doc["runs"].values()}
    cur = next((s for s in sorted(present) if s.startswith("curated")), None)
    rnd = next((s for s in sorted(present) if s.startswith("random_") and s != "random_frames"), None)
    return cur, rnd


def save_paired_seeds(paired_path: Path, runs_root: Path) -> Path:
    """시드를 합친 짝지은 결과(예: results_paired_5seeds.json)를 검사하고, 시드+위치 신뢰구간을 계산해 넣어 저장한다."""
    from analysis import robust_ci as RC  # 저장할 때만 쓴다 (curation-agent 폴더에서 실행)
    doc = json.loads(Path(paired_path).read_text(encoding="utf-8-sig"))
    run_dir = runs_root / doc["run_id"]
    plan = json.loads((run_dir / "plan" / "plan.json").read_text(encoding="utf-8"))
    if doc.get("mode") != "paired" or doc.get("fingerprint") != plan["fingerprint"]:
        raise ValueError("같은 계획의 짝지은 결과가 아니다 (mode·지문 확인)")
    if doc.get("policy_seed") != "EVAL_SEED+i":
        raise ValueError("행동 난수를 고정하지 않은 재평가는 짝지은 비교에 쓰지 않는다")
    if any(r["set"] not in plan["sets"] for r in doc["runs"].values()):
        raise ValueError("계획에 없는 묶음이 있다")
    if len({len(r["outcomes"]) for r in doc["runs"].values()}) != 1:
        raise ValueError("실행마다 시험 수가 다르다")
    cur, rnd = _cur_rnd(doc)
    doc["robust"] = {"gain_vs_random": RC.analyze(doc, cur, rnd), "drop_vs_full": RC.analyze(doc, "train", cur),
                     "bootstrap": {"reps": RC.B, "seed": RC.SEED}}
    body = json.dumps(doc, ensure_ascii=False, indent=1)
    (run_dir / "results").mkdir(exist_ok=True)
    dst = run_dir / "results" / "results_paired_seeds.json"
    dst.write_text(body, encoding="utf-8")
    RESULTS_STORE.mkdir(parents=True, exist_ok=True)
    (RESULTS_STORE / f"{plan['fingerprint']}_paired_seeds.json").write_text(body, encoding="utf-8")
    return dst


def _load_paired_seeds(run_dir: Path, plan: dict) -> dict | None:
    for f in (run_dir / "results" / "results_paired_seeds.json", RESULTS_STORE / f"{plan['fingerprint']}_paired_seeds.json"):
        if f.exists():
            doc = json.loads(f.read_text(encoding="utf-8"))
            if doc.get("fingerprint") != plan["fingerprint"]:
                raise ValueError("시드를 합친 짝지은 결과의 지문이 학습 계획과 다르다")
            return doc
    return None


def seeds_report(doc: dict) -> dict:
    """시드를 합친 짝지은 결과에 미리 정한 추가 분석 규칙으로 판정한다. 키는 seeds_* (주 판정 paired_*와 구분)."""
    cur, rnd = _cur_rnd(doc)
    rob = doc.get("robust") or {}
    n_pos = sorted({len(r["outcomes"]) for r in doc["runs"].values()})
    out: dict = {}
    g = paired_diff(doc, cur, rnd)
    n = g["n_seeds"]
    higher = sum(1 for v in g["per_seed_diff"].values() if v > 0)
    ok = g["ci95"][0] > 0 and higher >= SEEDS_MIN_HIGHER
    rg = rob.get("gain_vs_random")
    out["seeds_gain_vs_random"] = {
        **{k: g[k] for k in ("diff", "ci95", "n_pairs", "n_seeds", "per_seed_diff")},
        "ci95_seed_position": rg["ci95_seed_and_position"] if rg else None, "higher_seeds": higher,
        "verdict": "차이 있음 (높음)" if ok else "구분 불가",
        "note": f"시드 {n}개 중 {higher}개에서 선별이 높음. 규칙: 신뢰구간 0 위 + {SEEDS_MIN_HIGHER}개 이상 높음",
        "question": f"선별 - 무작위, 학습 시드 {n}개 (추가 분석)"}
    d = paired_diff(doc, "train", cur)
    rd = rob.get("drop_vs_full")
    drop = {**{k: d[k] for k in ("diff", "n_pairs", "n_seeds", "per_seed_diff")}, "target": MAX_DROP,
            "question": f"전체 - 선별, 학습 시드 {n}개 (추가 분석, 하락 5%p 이내)"}
    if rd:
        lo, hi = rd["ci95_seed_and_position"]
        # 하락 기준의 근거가 시드+위치 신뢰구간이라 ci95에는 그 값을 넣는다 (기존 계산 값은 ci95_paired)
        drop.update(ci95=[lo, hi], ci95_paired=d["ci95"], confirmed=hi <= MAX_DROP,
                    verdict="하락 기준 충족" if hi <= MAX_DROP else "하락 기준 미충족",
                    note=f"시드+위치 신뢰구간 위쪽 끝 {hi * 100:+.1f}%p (기준 +5%p 이하)")
    else:
        drop.update(ci95=d["ci95"], confirmed=False, verdict="판정 보류", note="시드+위치 신뢰구간이 없다 (save_paired_seeds로 저장)")
    out["seeds_drop_vs_full"] = drop
    out["label"] = f"추가 분석 · 학습 시드 {n}개 짝지은 비교 (같은 위치 {'/'.join(map(str, n_pos))}개, 규칙은 결과 보기 전에 정함)"
    return out


def main() -> None:
    import argparse
    p = argparse.ArgumentParser(description="코랩 학습 결과를 저장하고 비교표를 출력한다")
    p.add_argument("--save", type=Path, help="코랩 RESULTS_JSON을 저장한 파일 (시드 1)")
    p.add_argument("--save-seeds", type=Path, help="Kaggle 추가 시드 결과 results_seeds.json")
    p.add_argument("--paired", type=Path, help="짝지은 재평가 결과 results_paired.json (판정만 출력)")
    p.add_argument("--save-paired", type=Path, help="짝지은 재평가 결과를 실행 폴더와 지문 저장소에 저장 (주 판정)")
    p.add_argument("--save-paired-seeds", type=Path, help="시드를 합친 짝지은 결과를 저장 (추가 분석, 시드+위치 신뢰구간 계산)")
    p.add_argument("--runs-root", type=Path, default=Path("C:/curation-data/runs"))
    a = p.parse_args()
    if a.save_paired_seeds:
        dst = save_paired_seeds(a.save_paired_seeds, a.runs_root)
        print(json.dumps(seeds_report(json.loads(dst.read_text(encoding="utf-8"))), ensure_ascii=False, indent=1))
        return
    if a.paired:
        print(json.dumps(paired_report(json.loads(a.paired.read_text(encoding="utf-8-sig"))), ensure_ascii=False, indent=1))
        return
    if not (a.save or a.save_seeds or a.save_paired):
        p.error("--save, --save-seeds, --save-paired, --paired 중 하나는 필요하다")
    if a.save_paired:
        dst = save_paired(a.save_paired, a.runs_root)
    else:
        dst = save_results(a.save, a.runs_root) if a.save else save_seed_results(a.save_seeds, a.runs_root)
    out = collect(dst.parent.parent)
    print(json.dumps({k: out[k] for k in ("status", "label", "table", "judgement")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
