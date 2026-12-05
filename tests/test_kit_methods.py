"""4-4 키트: 빠른 시험·확인 학습 노트북, GPU 메모리 기록, 결과를 보여 주는 규칙 (specs/04_intake/validation.md에 먼저 정함)."""
import json
import os
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from curation_tools import judge as J
from curation_tools import kit as K
from curation_tools import server as srv
from curation_tools import train_eval as T
from helpers import confirm

DATA = Path(os.environ.get("CURATION_DATA", "C:/curation-data/raw/can_mh_low_dim.hdf5"))
pytestmark = [pytest.mark.skipif(not DATA.exists(), reason="데이터 파일 없음"), pytest.mark.anyio]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "RUNS_ROOT", tmp_path / "runs")
    monkeypatch.setattr(srv, "EVENTS_PATH", tmp_path / "events.jsonl")
    monkeypatch.setattr(T, "RESULTS_STORE", tmp_path / "store")
    return tmp_path


async def make_kit(tmp, budget: int, sid: str, weights: str = ""):
    async with create_connected_server_and_client_session(srv.mcp._mcp_server) as s:
        async def call(name, args):
            res = await s.call_tool(name, args)
            assert not res.isError, res.content
            return json.loads(res.content[0].text)

        await call("analyze_data", {"session_id": sid})
        await confirm(s, sid, budget, weights=weights or None)
        await call("select_demos", {"budget": budget, "weights": weights, "session_id": sid})
        await call("review_selection", {"session_id": sid})
        kit = await call("build_kit", {"session_id": sid})
    run = tmp / "runs" / kit["run_id"]
    return kit, run, json.loads((run / "plan" / "plan.json").read_text(encoding="utf-8"))


def source(run: Path, name: str) -> str:
    nb = json.loads((run / "kit" / name).read_text(encoding="utf-8"))
    return "".join("".join(c["source"]) for c in nb["cells"])


def results(plan: dict, mode: str, sets: dict[str, int], n: int = 30) -> dict:
    """키트 노트북(빠른 시험·확인 학습)이 만드는 결과 파일 형식. sets: 묶음 → 성공 횟수."""
    epoch = str(plan["config"]["num_epochs"] if mode == "quick" else plan["confirm"]["epoch"])
    runs = {f"{name}|seed1": {"set": name, "seed": 1, "by_epoch": {epoch: {"outcomes": [1] * k + [0] * (n - k)}}} for name, k in sets.items()}
    return {"fingerprint": plan["fingerprint"], "run_id": plan["run_id"], "mode": mode, "eval_seed": 12345, "policy_seed": "EVAL_SEED+i",
            "runs": runs, "resources": {"gpu_name": "Tesla T4", "gpu_memory_peak_mb": 1234, "gpu_memory_total_mb": 15360}}


async def test_kit_has_quick_and_confirm_notebooks(isolated):
    kit, run, plan = await make_kit(isolated, 135, "a")
    files = kit["kit_files"]
    assert [f for f in files if f.endswith(".ipynb")] == ["train_curated.ipynb", "train_compare.ipynb", "train_quick.ipynb", "train_confirm.ipynb"]
    assert plan["confirm"]["epoch"] == 200 and plan["confirm"]["eval_n"] == 30
    assert {k: len(v) for k, v in plan["confirm"]["sets"].items()} == {"curated_60": 60, "curated_135": 135, "train": 270}
    assert plan["confirm"]["sets"]["curated_135"] == plan["sets"]["curated_135"]
    assert (files["train_quick.ipynb"]["minutes"], files["train_quick.ipynb"]["compare_minutes"]) == (13, 39)
    assert files["train_confirm.ipynb"]["runs"] == 3

    quick, conf, formal = (source(run, n) for n in ("train_quick.ipynb", "train_confirm.ipynb", "train_curated.ipynb"))
    assert "MODE = 'quick'" in quick and "EVAL_N = {400: 30}" in quick and "COMPARE = False" in quick
    assert "MODE = 'confirm'" in conf and "EVAL_N = {200: 30}" in conf and "ckpt_{PLAN[\"fp\"]}_confirm" in conf
    assert "('curated_60', 1), ('curated_135', 1), ('train', 1)" in conf
    assert "MODE = 'main'" in formal and "EVAL_N = {200: 30, 400: 100}" in formal
    for src in (quick, conf, formal):
        assert "nvidia-smi" in src and "doc['resources'] = resources()" in src and "SETUP_SEC" in src
    readme = (run / "kit" / "README.txt").read_text(encoding="utf-8")
    assert "train_quick.ipynb" in readme and "train_confirm.ipynb" in readme and "GPU 메모리" in readme


async def test_notebook_cells_are_valid_python(isolated):
    _, run, _ = await make_kit(isolated, 135, "s")
    for name in ("train_curated.ipynb", "train_compare.ipynb", "train_quick.ipynb", "train_confirm.ipynb"):
        nb = json.loads((run / "kit" / name).read_text(encoding="utf-8"))
        for c in nb["cells"]:
            if c["cell_type"] == "code":
                lines = [l.split(l.lstrip())[0] + "pass" if l.lstrip().startswith(("!", "%")) else l
                         for l in "".join(c["source"]).splitlines()]
                compile("\n".join(lines), f"{name}:{c['id']}", "exec")


async def test_confirm_sets_follow_the_chosen_count_and_weights(isolated):
    _, _, plan = await make_kit(isolated, 60, "b")
    assert {k: len(v) for k, v in plan["confirm"]["sets"].items()} == {"curated_60": 60, "curated_135": 135, "train": 270}
    assert plan["confirm"]["sets"]["curated_60"] == plan["sets"]["curated_60"]
    _, _, custom = await make_kit(isolated, 135, "w", weights="0,1,1,1")
    _, _, base = await make_kit(isolated, 135, "x")
    assert custom["confirm"]["sets"]["curated_60"] != base["confirm"]["sets"]["curated_60"]


async def test_quick_result_shows_trials_without_the_drop_rule(isolated):
    _, _, plan = await make_kit(isolated, 135, "q")
    only = J.judge(results(plan, "quick", {"curated_135": 20}), isolated / "runs")
    assert only["kind"] == "quick" and only["title"] == "빠른 시험" and only["rates"]["curated"]["rollouts"] == 30
    assert "30번" in only["note"] and only["differences"] == []
    full = J.judge(results(plan, "quick", {"curated_135": 29, "random_135": 5, "train": 28}), isolated / "runs")
    assert [d["label"] for d in full["differences"]] == ["선별 − 무작위", "선별 − 전체"]
    assert [d["text"] for d in full["differences"]] == ["차이 있음", "구분할 수 없음"]
    assert "drop_vs_full" not in full and "gain_vs_random" not in full and "충족" not in json.dumps(full, ensure_ascii=False)
    assert full["resources"]["gpu_memory_peak_mb"] == 1234


async def test_confirm_result_is_not_a_judgement(isolated):
    _, _, plan = await make_kit(isolated, 135, "c")
    got = J.judge(results(plan, "confirm", {"curated_60": 0, "curated_135": 1, "train": 2}), isolated / "runs")
    assert got["kind"] == "confirm" and got["title"] == "확인용, 판정 아님" and got["epoch"] == 200
    assert list(got["rates"]) == ["선별 60개", "선별 135개", "전체 270개"]
    assert "묶음끼리 구분할 수 없음" in got["note"] and got["evidence"]["rows"] == []
    assert not {"differences", "gain_vs_random", "drop_vs_full"} & set(got)
    apart = J.judge(results(plan, "confirm", {"curated_60": 0, "curated_135": 28, "train": 29}), isolated / "runs")
    assert "구분할 수 없음" not in apart["note"] and "판정" in apart["note"]


async def test_wrong_trial_count_or_set_is_refused(isolated):
    _, _, plan = await make_kit(isolated, 135, "r")
    for mode, sets, n in (("quick", {"curated_135": 20}, 100), ("confirm", {"curated_135": 5}, 10), ("confirm", {"random_135": 5}, 30)):
        with pytest.raises(ValueError):
            J.judge(results(plan, mode, sets, n), isolated / "runs")
    with pytest.raises(ValueError):                        # 빠른 시험 결과를 정식 결과로 올릴 수 없다 (epoch은 같아도 mode가 다름)
        J.judge({**results(plan, "quick", {"curated_135": 20}), "mode": "pilot"}, isolated / "runs")


def test_methods_table_no_longer_says_coming_soon():
    from curation_tools import plans as P
    md = P.methods_md("can_mh", 135)
    assert "추가 예정" not in md and "train_quick.ipynb" in md and "train_confirm.ipynb" in md and "판정 안 함" in md


def test_data_without_experiments_is_told_to_run_the_confirm_notebook():
    from curation_tools import plans as P
    for name in ("transport_mh", "my_data"):
        note = P.no_evidence_note(name)
        assert "근거 없음" in note and "train_confirm.ipynb" in note
        assert note in P.methods_md(name, 150)
    assert P.no_evidence_note("lift_mh") == "" and P.no_evidence_note("can_mh") == "" and "근거 없음:" not in P.methods_md("can_mh", 135)


def test_measured_memory_line(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "MEASURED_PATH", tmp_path / "measured.json")
    assert "측정 안 됨" in K.memory_line()
    (tmp_path / "measured.json").write_text(json.dumps({"gpu_name": "Tesla T4", "gpu_memory_peak_mb": 1530, "dataset": "lift_mh",
                                                        "method": "확인 학습"}), encoding="utf-8")
    line = K.memory_line()
    assert "Tesla T4" in line and "1.5GB" in line and "lift_mh" in line


async def test_result_file_from_the_notebook_cells_is_accepted(isolated, tmp_path):
    """학습만 가짜로 두고 노트북의 계획·자원 기록·실행 셀을 그대로 실행해, 나온 결과 파일이 판정되는지 본다."""
    import types
    _, run, plan = await make_kit(isolated, 135, "n")
    torch = types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: False))
    for name, kind, epoch in (("train_quick.ipynb", "quick", "400"), ("train_confirm.ipynb", "confirm", "200")):
        cells = {c["id"]: "".join(c["source"]) for c in json.loads((run / "kit" / name).read_text(encoding="utf-8"))["cells"]}
        base = tmp_path / kind
        base.mkdir()

        def run_set(set_name, cfg, eval_n):
            return 5, {str(ep): {"success": 3, "rollouts": n, "outcomes": [1] * 3 + [0] * (n - 3), "eval_sec": 1} for ep, n in eval_n.items()}

        ns = {"BASE": str(base), "ENV": "kaggle", "SETUP_SEC": 7, "torch": torch, "run_set": run_set, "EVAL_SEED": 12345}
        exec("import json, os\n", ns)
        exec(cells["s3"], ns)
        exec(cells["s6c"], ns)
        ns["_gpu_sample"] = lambda: None                      # 이 컴퓨터의 GPU 값에 기대지 않는다
        ns["GPU_PEAK"].update(peak=1500, total=15360, name="Tesla T4", before=100)
        exec(cells["s7"], ns)
        doc = json.loads((base / "curation_results" / f"results_{kind}_{plan['fingerprint']}.json").read_text(encoding="utf-8"))
        assert doc["mode"] == kind and doc["resources"]["setup_sec"] == 7 and list(doc["runs"]) and epoch in doc["eval_n"]
        got = J.judge(doc, isolated / "runs")
        assert got["kind"] == kind and got["resources"]["gpu_memory_peak_mb"] == 1500


def test_kit_for_data_without_experiments_never_promises_similar_results(isolated):
    plan = {"dataset": {"name": "my_data"}, "order": ["curated_20"], "sets": {"curated_20": ["demo_1"], "train": ["demo_1", "demo_2"]}}
    assert "근거표" not in K.kit_kinds(plan)["curated"]["after"] and "근거 없음" in K.kit_kinds(plan)["curated"]["after"]
    assert "근거표" in K.kit_kinds({**plan, "dataset": {"name": "can_mh"}})["curated"]["after"]


async def test_install_cell_has_the_fix_for_the_failed_kaggle_run(isolated):
    """2026-12-05 Square 파일럿이 설치에서 실패한 세 원인의 수정과 사전 점검이 모든 키트 노트북에 들어 있다."""
    _, run, _ = await make_kit(isolated, 135, "i")
    for name in ("train_curated.ipynb", "train_compare.ipynb", "train_quick.ipynb", "train_confirm.ipynb"):
        nb = json.loads((run / "kit" / name).read_text(encoding="utf-8"))
        cells = {c["id"]: "".join(c["source"]) for c in nb["cells"]}
        s2 = cells["s2"]
        assert "pip uninstall -y -q mujoco" in s2 and "--force-reinstall" not in s2
        assert "CMAKE_POLICY_VERSION_MINIMUM=3.5 pip install -q egl_probe" in s2 and "os.makedirs(WORK, exist_ok=True)" in s2
        assert "WORK = '/kaggle/temp'\n" not in s2 and "사전 점검 통과" in cells["s6d"]
        assert list(cells).index("s6d") < list(cells).index("s7")
