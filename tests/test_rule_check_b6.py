"""B6 두 팔 신호 계산과 판정 (작은 시험 파일)."""
import h5py
import numpy as np
import pytest

from analysis import rule_check_b6 as B


def demo(f, name, moves0, moves1, grip0, grip1, width=14):
    g = f.create_group(f"data/{name}")
    n = len(moves0) + 1
    g.attrs["num_samples"] = n
    for i, moves in enumerate((moves0, moves1)):
        pos = np.zeros((n, 3))
        pos[1:, 0] = np.cumsum(moves)
        g.create_dataset(f"obs/robot{i}_eef_pos", data=pos)
    a = np.zeros((n, width))
    a[:, 6] = grip0
    if width == 14:
        a[:, 13] = grip1
    g.create_dataset("actions", data=a)
    return g


def test_two_arm_features(tmp_path):
    with h5py.File(tmp_path / "t.hdf5", "w") as f:
        g = demo(f, "demo_0", [0.01, 0.0, 0.0], [0.0, 0.02, 0.0], [-1, 1, 1, -1], [-1, -1, 1, 1])
        out = B.two_arm_features(g)
        assert out["length"] == 4 and out["gripper_switches"] == 3
        assert out["path_length"] == pytest.approx(0.03) and out["idle_ratio"] == pytest.approx(1 / 3)  # 둘 다 멈춘 프레임만
        with pytest.raises(ValueError):
            B.two_arm_features(demo(f, "demo_1", [0.0], [0.0], [1, 1], [1, 1], width=7))


@pytest.mark.parametrize("direction, verdict", [(1, "통과"), (-1, "반대")])
def test_judge_direction(direction, verdict):
    # direction 1: 숙련도가 높을수록 모든 신호가 작다 (점수가 낮아 좋음)
    levels = {f"demo_{i}": i % 5 for i in range(60)}
    pool = [{"id": k, **{s: float(10 - direction * v) for s in ("length", "idle_ratio", "path_length", "gripper_switches")}}
            for k, v in levels.items()]
    assert B.judge(pool, levels)["verdict"] == verdict
    assert B.judge(pool[:10], levels)["verdict"] == "점검 불가"
