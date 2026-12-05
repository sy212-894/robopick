"""Square 시험 길이 진단 노트북: 가짜 환경으로 설정, 시험, 실행 셀을 실제로 돌려 본다."""
import json
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "kaggle"))
import build_square_horizon_notebook as h  # noqa: E402


def pilot():
    runs = {}
    for name in ("train", "random_150"):
        runs[f"{name}|seed101"] = {"set": name, "seed": 101,
                                   "by_epoch": {str(e): {"outcomes": [1] * 10 + [0] * 20} for e in h.EPOCHS}}
    return {"mode": "pilot", "fingerprint": "abc", "config": {"rollout_horizon": 400}, "runs": runs}


def test_cells_run_with_a_fake_env(tmp_path, monkeypatch):
    nb = h.build(pilot())
    cells = {c["id"]: "".join(c["source"]) for c in nb["cells"]}
    for cid in ("s3", "s4", "s5", "s6"):
        compile(cells[cid], cid, "exec")
    for name in ("train", "random_150"):
        for ep in h.EPOCHS:
            d = tmp_path / "in" / "k" / "square" / "ckpt_abc" / f"{name}_s101"
            d.mkdir(parents=True, exist_ok=True)
            (d / f"model_epoch_{ep}.pth").write_bytes(b"x")

    # 시험 i번(0~9)은 100 step, 10~14번은 450 step에 성공하고 나머지는 실패하는 환경
    state = {"i": -1}

    class Env:
        def reset(self):
            state["i"] += 1
            self.t = 0
            return {}

        def step(self, action):
            self.t += 1
            return {}, 0, False, {}

        def is_success(self):
            i = state["i"] % 30
            return {"task": (i < 10 and self.t >= 100) or (10 <= i < 15 and self.t >= 450)}

    class Policy:
        def start_episode(self):
            pass

        def __call__(self, ob):
            return 0

    def load_policy(**kw):
        state["i"] = -1
        return Policy(), {}

    utils = types.SimpleNamespace(policy_from_checkpoint=load_policy, env_from_checkpoint=lambda **kw: (Env(), None))
    root = types.ModuleType("robomimic")
    sub = types.ModuleType("robomimic.utils")
    sub.file_utils = utils
    root.utils = sub
    torch = types.SimpleNamespace(device=lambda x: x, manual_seed=lambda s: None,
                                  cuda=types.SimpleNamespace(is_available=lambda: False))
    for key, mod in (("robomimic", root), ("robomimic.utils", sub), ("robomimic.utils.file_utils", utils), ("torch", torch)):
        monkeypatch.setitem(sys.modules, key, mod)

    setup = cells["s3"].replace("/kaggle/input", (tmp_path / "in").as_posix()).replace("/kaggle/working", tmp_path.as_posix())
    ns = {"WORK": tmp_path.as_posix()}
    for source in (setup, cells["s4"], cells["s5"], cells["s6"]):
        exec(source, ns)
    doc = json.loads(Path(ns["OUT"]).read_text(encoding="utf-8"))
    assert len(doc["runs"]) == 10
    row = doc["runs"]["train|400"]
    assert (row["success_400"], row["success_500"], row["matched_400"]) == (10, 15, 30)
