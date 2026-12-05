"""LeRobot 진단과 참고 순서. 파일 읽기 시험은 pyarrow가 있는 환경에서만 돈다."""
import json

import numpy as np
import pytest

from curation_tools import lerobot as L

NAMES = ["a.pos", "b.pos", "gripper.pos"]


def episode(n, step, grip):
    s = np.zeros((n, 3))
    s[:, 0] = np.arange(n) * step
    s[:, 2] = np.resize(grip, n) if np.isscalar(grip) else grip
    return s


def test_gripper_ignores_noise_near_middle():
    g = [0, 0, 49, 51, 49, 100, 100, 51, 0]  # 가운데 근처의 흔들림은 세지 않는다
    f = L.features(episode(len(g), 1.0, g), 0.0, 100.0)
    assert f["gripper_switches"] == 2 and f["idle_ratio"] == 0 and f["path_length"] == pytest.approx(8.0)
    assert L.features(episode(5, 0.1, 3.0), 3.0, 3.0) == {"length": 5, "path_length": pytest.approx(0.4), "idle_ratio": 1.0, "gripper_switches": 0}
    with pytest.raises(ValueError):
        L.features(episode(1, 1.0, 0.0), 0.0, 1.0)


def test_diagnose_orders_all_without_recommending():
    pytest.importorskip("h5py")  # 품질 점수는 선별 도구의 계산을 쓴다
    data = {"name": "d", "robot": "arm", "task": "pick", "episodes": {i: episode(n, 1.0, 0.0) for i, n in enumerate([30, 20, 25])}}
    r = L.diagnose_data(data)
    assert [x["id"] for x in r["reference_order"]] == ["episode_1", "episode_2", "episode_0"]
    assert r["constant_signals"] == ["정지 비율", "그리퍼 개폐"]
    md = L.message_md(r)
    assert "참고 순서" in md and "점수 순" in md and "근거 없음" not in md and "관절 값의 변화" in md and "만들지 않는 것: 추천 개수" in md
    assert not any(k in r for k in ("budget", "recommend", "kit"))


def test_motionless_episodes_are_listed_and_not_ordered():
    pytest.importorskip("h5py")
    still, one = episode(40, 0.01, 0.0), np.ones((1, 3))  # 아주 조금 흔들리기만 한 것도 뺀다
    data = {"name": "d", "robot": "arm", "task": "", "episodes": {0: episode(30, 1.0, 0.0), 1: still, 2: episode(20, 1.0, 0.0), 3: one}}
    r = L.diagnose_data(data)
    assert r["n_demos"] == 4 and r["excluded_motionless"] == ["episode_1", "episode_3"]
    assert [x["id"] for x in r["reference_order"]] == ["episode_2", "episode_0"]
    assert "뺀 에피소드 2개" in L.message_md(r)


def info(root, **over):
    base = {"codebase_version": "v3.0", "robot_type": "arm", "total_episodes": 2, "total_frames": 5,
            "features": {"observation.state": {"names": NAMES}}}
    (root / "meta").mkdir(parents=True, exist_ok=True)
    (root / "meta" / "info.json").write_text(json.dumps({**base, **over}), encoding="utf-8")


@pytest.mark.parametrize("over, message", [({"codebase_version": "v2.1"}, "v3"),
                                           ({"features": {"observation.state": {"names": ["a.pos", "b.pos"]}}}, "gripper.pos")])
def test_unsupported_dataset_is_rejected(tmp_path, over, message):
    info(tmp_path, **over)
    assert L.is_lerobot(tmp_path)
    with pytest.raises(ValueError, match=message):
        L.read_info(tmp_path)


def test_both_gripper_names_are_accepted(tmp_path):
    info(tmp_path, features={"observation.state": {"names": ["main_a", "main_gripper"]}})
    assert L.read_info(tmp_path)["total_episodes"] == 2


def test_read_sorts_frames_and_rejects_partial_data(tmp_path):
    pa = pytest.importorskip("pyarrow")
    import pyarrow.parquet as pq

    info(tmp_path)
    (tmp_path / "data" / "chunk-000").mkdir(parents=True)
    rows = [(1, 1), (0, 2), (0, 0), (1, 0), (0, 1)]  # (에피소드, 프레임)을 섞어서
    pq.write_table(pa.table({"observation.state": [[10.0 * e + f, 0.0, 0.0] for e, f in rows],
                             "episode_index": [e for e, _ in rows], "frame_index": [f for _, f in rows]}),
                   tmp_path / "data" / "chunk-000" / "file-000.parquet")
    d = L.read(tmp_path)
    assert [list(d["episodes"][i][:, 0]) for i in (0, 1)] == [[0, 1, 2], [10, 11]]
    info(tmp_path, total_episodes=3)
    with pytest.raises(ValueError, match="일부만"):
        L.read(tmp_path)
