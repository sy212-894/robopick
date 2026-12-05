"""LIBERO 진단과 참고 순서 (작은 시험 파일)."""
import json

import h5py
import numpy as np
import pytest

from curation_tools import libero as L

XML = """<mujoco><worldbody>
<body name="robot"><joint name="j1"/><body name="hand"><joint name="g1" type="slide"/></body></body>
<body name="cup"><joint name="cup_joint0" type="free"/></body>
</worldbody></mujoco>"""
NQ, NV = 9, 8


def make(path, lengths, state_width=1 + NQ + NV, drop=None):
    with h5py.File(path, "w") as f:
        data = f.create_group("data")
        data.attrs["env_args"] = json.dumps({"env_name": "Libero_Test"})
        data.attrs["problem_info"] = json.dumps({"language_instruction": "pick up the cup"})
        for i, n in enumerate(lengths):
            g = data.create_group(f"demo_{i}")
            g.attrs["model_file"] = XML
            pos = np.zeros((n, 3))
            pos[:, 0] = np.linspace(0, 0.01 * n, n)
            pos[:, 1] = i * 0.1
            if drop != "obs/ee_pos":
                g.create_dataset("obs/ee_pos", data=pos)
            a = np.zeros((n, 7))
            a[:, 6] = -1
            g.create_dataset("actions", data=a)
            s = np.zeros((n, state_width))
            s[:, 3:6] = [0.5 + 0.01 * i, -0.2, 0.9]  # 시각 1칸 + 관절 2칸 뒤가 컵 위치
            g.create_dataset("states", data=s)
    return path


def test_diagnose_orders_all_without_recommending(tmp_path):
    p = make(tmp_path / "a.hdf5", [30, 20, 25])
    assert L.is_libero(p)
    r = L.diagnose(p)
    assert [x["id"] for x in r["reference_order"]] == ["demo_1", "demo_2", "demo_0"]  # 짧고 덜 돌아간 것부터
    assert r["constant_signals"] == ["정지 비율", "그리퍼 개폐"] and r["task"] == "pick up the cup"
    assert r["object_start_spread"] == {"cup": {"x_range_m": 0.02, "y_range_m": 0.0}}
    md = L.message_md(r)
    assert "참고 순서" in md and "점수 순" in md and "근거 없음" not in md and "만들지 않는 것: 추천 개수" in md
    assert not any(k in r for k in ("budget", "recommend", "kit"))


def test_unreadable_object_position_is_reported(tmp_path):
    r = L.diagnose(make(tmp_path / "b.hdf5", [20, 25], state_width=30))
    assert r["object_start_spread"] is None and len(r["reference_order"]) == 2
    assert "읽지 못했습니다" in L.message_md(r)


def test_missing_item_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="obs/ee_pos"):
        L.diagnose(make(tmp_path / "c.hdf5", [20], drop="obs/ee_pos"))
