"""2단계 B1·B2 노트북 생성과 판정. 노트북의 실행 셀은 학습을 가짜로 바꿔 끝까지 돌리고 판정 코드에 넣는다."""
import base64
import json
import re
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "kaggle"))
import build_stage2_notebooks as B  # noqa: E402
from analysis import judge_stage2 as J  # noqa: E402


def plan(dataset: str) -> dict:
    ids = [f"demo_{i}" for i in range(270)]
    return {"fingerprint": B.SOURCE_FINGERPRINT[dataset], "run_id": "R-test",
            "dataset": {"name": dataset, "hf_path": f"v1.5/{dataset}.hdf5", "sha256": "x"},
            "sets": {"curated_150": ids[:150], "random_150": ids[120:], "train": ids, "random_frames": ids[:5]}}


def src(nb: dict, cid: str) -> str:
    return "".join(next(c for c in nb["cells"] if c["id"] == cid)["source"])


def setup_plan(nb: dict) -> dict:
    return json.loads(zlib.decompress(base64.b64decode(re.search(r"PLAN_B64 = '([^']+)'", src(nb, "s3")).group(1))))


def run_notebook(nb: dict, tmp_path: Path, success) -> dict:
    """설정 셀의 값과 실행 셀(s7)을 그대로 돌린다. 학습과 시험만 가짜다."""
    class Torch:
        class cuda:
            is_available = staticmethod(lambda: False)

    p = setup_plan(nb)
    s3 = src(nb, "s3")
    env = {"json": json, "os": __import__("os"), "torch": Torch, "PLAN": p, "OUTDIR": str(tmp_path),
           "MODE": re.search(r"MODE = '(\w+)'", s3).group(1), "TAG": re.search(r"TAG = '(\w*)'", s3).group(1),
           "JOBS": eval(re.search(r"JOBS = (.+)", s3).group(1)), "EVAL_N": eval(re.search(r"EVAL_N = (.+)", s3).group(1)),
           "EVAL_SEED": int(re.search(r"EVAL_SEED = (\d+)", src(nb, "s6")).group(1))}

    def run_set(name, cfg, eval_n):
        rows = {}
        for ep, n in eval_n.items():
            k = success(name, cfg["seed"], ep, n)
            rows[str(ep)] = {"success": k, "rollouts": n, "outcomes": [1] * k + [0] * (n - k), "eval_sec": 1}
        return 1, rows

    env["run_set"] = run_set
    exec(src(nb, "s7"), env)
    return json.loads(Path(env["OUT"]).read_text(encoding="utf-8"))


@pytest.mark.parametrize("good_from, ok", [(2, True), (9, False)])
def test_truncated_download_is_fetched_again(tmp_path, good_from, ok):
    """셀을 그대로 돌리되 wget만 가짜로 바꾼다: 처음에는 잘린 파일을 남긴다."""
    import hashlib
    nb = B.build(plan("square_mh"), "b1")["10_b1_square_s1.ipynb"]
    assert "DATA_SHA = 'x'" in src(nb, "s3")
    cell = re.sub(r"!wget .*", "wget()", src(nb, "s4"))
    calls = []
    env = {"os": __import__("os"), "WORK": tmp_path.as_posix(), "PLAN": {"dataset": "d", "hf_path": "p"},
           "DATA_SHA": hashlib.sha256(b"whole").hexdigest()}
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "d.hdf5").write_bytes(b"who")  # 앞선 실행이 남긴 잘린 파일

    def wget():
        calls.append(1)
        Path(env["DATA"]).write_bytes(b"whole" if len(calls) >= good_from else b"wh")

    env["wget"] = wget
    environ = dict(env["os"].environ)
    try:
        if ok:
            exec(cell, env)
            assert len(calls) == good_from and Path(env["DATA"]).read_bytes() == b"whole"
        else:
            with pytest.raises(RuntimeError):
                exec(cell, env)
    finally:
        env["os"].environ.clear()
        env["os"].environ.update(environ)


def test_b1_notebooks_follow_rules(tmp_path):
    nbs = B.build(plan("square_mh"), "b1")
    assert sorted(nbs) == [f"10_b1_square_s{i}.ipynb" for i in (1, 2, 3)]
    plans = [setup_plan(n) for n in nbs.values()]
    assert len({p["fp"] for p in plans}) == 1
    cfg = plans[0]["config"]
    assert (cfg["num_epochs"], cfg["rollout_horizon"], cfg["steps_per_epoch"], cfg["batch_size"]) == (600, 500, 100, 100)
    assert {k: len(v) for k, v in plans[0]["sets"].items()} == {"curated_150": 150, "random_150": 150, "train": 270}
    for i, name in enumerate(sorted(nbs), 1):
        s3 = src(nbs[name], "s3")
        assert f"JOBS = [('curated_150', {i}), ('random_150', {i}), ('train', {i})]" in s3
        assert "EVAL_N = {600: 100}" in s3 and "EVAL_SEED = 12395" in src(nbs[name], "s6")


def test_code_cells_compile():
    for nbs in (B.build(plan("square_mh"), "b1"), B.build(plan("lift_mh"), "b2_pilot"), B.build(plan("lift_mh"), "b2_main", 80)):
        for nb in nbs.values():
            for c in nb["cells"]:
                if c["cell_type"] == "code":
                    # 셸 명령(!, %) 줄은 같은 들여쓰기의 pass로 바꾼다
                    text = "".join(re.sub(r"^(\s*)[!%].*", r"\1pass", line) for line in c["source"])
                    compile(text, c["id"], "exec")


def test_wrong_plan_or_epoch_is_rejected():
    with pytest.raises(ValueError):
        B.build(plan("lift_mh"), "b1")
    with pytest.raises(ValueError):
        B.build(dict(plan("square_mh"), fingerprint="other"), "b1")
    with pytest.raises(ValueError):
        B.build(plan("lift_mh"), "b2_main", 100)


@pytest.mark.parametrize("train, expected", [({40: 4, 80: 10, 120: 20, 160: 20, 200: 20}, 80),
                                             ({40: 0, 80: 1, 120: 5, 160: 9, 200: 9}, None)])
def test_b2_pilot_picks_epoch(tmp_path, train, expected):
    nb = B.build(plan("lift_mh"), "b2_pilot")["11_b2_lift_pilot.ipynb"]
    doc = run_notebook(nb, tmp_path, lambda name, seed, ep, n: train[ep] if name == "train" else 0)
    assert set(doc["runs"]) == {"train|seed1", "random_150|seed1"} and doc["eval_seed"] == 99000
    assert J.pick_epoch(doc) == expected


def results(tmp_path, experiment, rates, epoch=None):
    ds = J.EXPERIMENTS[experiment]["dataset"]
    nbs = B.build(plan(ds), "b1" if experiment == "b1" else "b2_main", epoch)
    return [run_notebook(nb, tmp_path / name, lambda s, seed, ep, n: rates[s]) if (tmp_path / name).mkdir() is None else None
            for name, nb in nbs.items()]


def test_judge_pass(tmp_path):
    out = J.judge("b1", results(tmp_path, "b1", {"curated_150": 60, "random_150": 40, "train": 55}))
    assert out["status"] == "판정" and out["pooled"]["train"]["rollouts"] == 300
    assert out["criterion1"]["result"] == "차이 있음 (선별이 높음)" and out["criterion1"]["target_met"]
    assert out["criterion2"]["result"] == "하락 5%p 이내 확인"


def test_judge_invalid_and_incomplete(tmp_path):
    docs = results(tmp_path, "b1", {"curated_150": 40, "random_150": 20, "train": 19})
    assert J.judge("b1", docs)["status"] == "판정 안 함"
    partial = J.judge("b1", docs[:2])
    assert partial["status"] == "판정 전" and len(partial["missing"]) == 3
    with pytest.raises(ValueError):
        J.judge("b1", [docs[0], docs[0]])
    with pytest.raises(ValueError):
        J.judge("b2", docs)


def test_judge_ceiling(tmp_path):
    out = J.judge("b2", results(tmp_path, "b2", {"curated_150": 100, "random_150": 96, "train": 100}, epoch=80))
    assert out["epoch"] == 80 and out["criterion1"]["result"] == "구분 불가" and "천장" in out["criterion1"]["note"]
