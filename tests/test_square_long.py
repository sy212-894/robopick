"""B1b Square 장기 학습 노트북 생성과 학습 길이 선택. GPU 없이, 학습과 시험은 가짜로 바꿔 흐름만 돌린다."""
import base64
import importlib.util
import json
import sys
import types
import zlib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "kaggle" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


B = load("build_square_long_notebook")
P = load("pick_square_epoch")
PLAN = {"run_id": "R-x", "dataset": {"name": "square_mh", "hf_path": "p", "sha256": "s"},
        "sets": {k: [f"demo_{i}" for i in range(3)] for k in
                 ["curated_150", "random_150", "train", "random_frames", "stratified_random_150"]}}


def cells(nb):
    return {c["id"]: "".join(c["source"]) for c in nb["cells"]}


def plan_in(nb):
    line = next(x for x in cells(nb)["s3"].splitlines() if x.startswith("PLAN_B64"))
    return json.loads(zlib.decompress(base64.b64decode(line.split("'")[1])))


def test_pilot_settings_follow_rules():
    nb = B.build(PLAN, "pilot")
    plan = plan_in(nb)
    assert plan["config"]["num_epochs"] == 2000 and sorted(plan["sets"]) == ["curated_150", "random_150", "train"]
    c = cells(nb)
    assert "JOBS = [('train', 101), ('random_150', 101)]" in c["s3"]
    assert "EVAL_N = {400: 30, 800: 30, 1200: 30, 1600: 30, 2000: 30}" in c["s3"]
    assert "EVAL_SEED = 99000" in c["s6"] and "12345" not in c["s6"]


def test_main_evaluates_600_and_chosen_epoch_on_new_positions():
    for epoch, last in ((400, 600), (1200, 1200)):
        nb = B.build(PLAN, "main", epoch, [1])
        c = cells(nb)
        assert plan_in(nb)["config"]["num_epochs"] == last and plan_in(nb)["config"]["judge_epoch"] == epoch
        assert f"EVAL_N = {{{min(epoch, 600)}: 100, {max(epoch, 600)}: 100}}" in c["s3"]
        assert "EVAL_SEED = 12395" in c["s6"]
    with pytest.raises(ValueError):
        B.build(PLAN, "main", 1000)


def test_fingerprint_same_across_seed_split_and_differs_by_mode():
    a, b = plan_in(B.build(PLAN, "main", 800, [1, 2])), plan_in(B.build(PLAN, "main", 800, [3]))
    assert a["fp"] == b["fp"] != plan_in(B.build(PLAN, "pilot"))["fp"]


def test_install_cell_fixes_and_preflight_before_training():
    nb = B.build(PLAN, "pilot")
    c = cells(nb)
    assert "os.makedirs(WORK, exist_ok=True)" in c["s2"] and "matplotlib egl_probe" not in c["s2"]
    assert c["s2"].index("pip uninstall -y -q mujoco") < c["s2"].index('"mujoco==3.3.0"') < c["s2"].index("import robosuite")
    ids = [x["id"] for x in nb["cells"]]
    assert ids.index("s6") < ids.index("s6b") < ids.index("s7")
    compile(c["s6b"], "s6b", "exec")
    compile("\n".join("pass" if x.lstrip().startswith(("!", "%")) and not x.startswith(" ") else x
                      for x in c["s2"].splitlines()), "s2", "exec")


def result(rates):
    return {"mode": "pilot", "eval_n": {str(e): 30 for e in rates},
            "runs": {"train|seed101": {"set": "train", "by_epoch": {str(e): {"success": k, "rollouts": 30} for e, k in rates.items()}}}}


def test_pick_epoch():
    assert P.pick(result({400: 3, 800: 15, 1200: 25})) == 800
    assert P.pick(result({400: 3, 800: 13, 1200: 13})) == 800
    assert P.pick(result({400: 3, 800: 11, 1200: 9})) is None
    with pytest.raises(ValueError):
        P.pick({**result({400: 3}), "eval_n": {"400": 30, "800": 30}})


def test_notebook_flow_runs_with_fake_training(tmp_path, monkeypatch):
    c = cells(B.build(PLAN, "pilot"))
    for src in c.values():  # 노트북의 !, % 줄을 빼고 모두 파이썬 문법에 맞아야 한다
        if src.startswith("#") and "import" in src:
            compile("\n".join("pass" if x.lstrip().startswith(("!", "%")) else x for x in src.splitlines()), "cell", "exec")
    torch = types.SimpleNamespace(device=lambda x: x, cuda=types.SimpleNamespace(is_available=lambda: False))
    mods = {"torch": torch, "numpy": types.ModuleType("numpy"), "robomimic": types.ModuleType("robomimic")}
    for name, attr in (("robomimic.config", "config_factory"), ("robomimic.scripts", None),
                       ("robomimic.scripts.train", "train"), ("robomimic.utils", None), ("robomimic.utils.file_utils", None)):
        mods[name] = types.ModuleType(name)
        if attr:
            setattr(mods[name], attr, None)
    mods["robomimic.utils"].file_utils = mods["robomimic.utils.file_utils"]
    for k, v in mods.items():
        monkeypatch.setitem(sys.modules, k, v)
    root = tmp_path.as_posix()
    g = {"WORK": root, "PDATA": "x"}
    calls = {"train": 0, "eval": 0}

    def fake_train(config, device):
        calls["train"] += 1
        out, every, last = config
        d = Path(out) / "x" / "models"
        d.mkdir(parents=True)
        for ep in range(every, last + 1, every):
            (d / f"model_epoch_{ep}.pth").write_text("m")

    def fake_eval(ckpt, n, horizon):
        calls["eval"] += 1
        return [1] * n

    for cid in ("s3", "s6", "s7"):
        if cid == "s7":
            g.update(train=fake_train, evaluate=fake_eval, make_config=lambda cfg, s, out, every: (out, every, cfg["num_epochs"]))
        exec(c[cid].replace("/kaggle/working/square", root + "/out"), g)
    doc = json.loads(next((tmp_path / "out").glob("results_pilot_*.json")).read_text())
    assert calls == {"train": 2, "eval": 10} and P.pick(doc) == 400
    assert len(list((tmp_path / "out").glob("ckpt_*/train_s101/eval_*.json"))) == 5
