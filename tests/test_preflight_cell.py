"""사전 점검 칸이 출력 통로를 원래대로 돌려놓는지 확인한다."""
import io
import os
import sys
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "kaggle"))
from build_square_long_notebook import PREFLIGHT  # noqa: E402


def test_preflight_restores_stdout(tmp_path):
    def train(config, device):
        sys.stdout = io.StringIO()  # robomimic의 train처럼 바꿔 놓고 돌려주지 않는다
        os.makedirs(tmp_path / "preflight" / "x" / "models")
        (tmp_path / "preflight" / "x" / "models" / "model_epoch_1.pth").write_bytes(b"")

    env = {"os": os, "PLAN": {"config": {}}, "WORK": str(tmp_path), "DEV": None, "train": train,
           "make_config": lambda *a: None, "evaluate": lambda *a: [0]}
    screen = io.StringIO()
    with redirect_stdout(screen):
        exec(PREFLIGHT, env)
        assert sys.stdout is screen
        print("다음 칸의 출력")
    assert "사전 점검 통과" in screen.getvalue() and "다음 칸의 출력" in screen.getvalue()
