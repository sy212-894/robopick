"""2단계 결과를 근거표에 반영하는 규칙 (specs/01_baseline/judgement_rules.md 2026-12-06). 가짜 결과 파일로 확인한다."""
import json

from analysis import judge_stage2 as J
from curation_tools import evidence as E
from curation_tools import judge as JU
from curation_tools import plans as P

OLD = {"dataset": "square_mh", "budget": 150, "experiment": "Square 150 (docs/06)", "source": "R-old",
       "rates": {"curated": {"set": "curated_150", "success": 50, "rollouts": 150, "rate": 0.3333, "ci95": [0.26, 0.41]}},
       "gain_vs_random": {"diff": 0.107, "ci95": [0.005, 0.208], "verdict": "차이 있음 (높음)", "n_seeds": 3},
       "drop_vs_full": {"diff": -0.1, "ci95": [-0.2, 0.08], "verdict": "구분 불가", "n_seeds": 3, "confirmed": False}}


def _write(root, exp, counts, seeds=(1, 2, 3)):
    """counts: 묶음별 100회 중 성공 수. 앞에서부터 성공."""
    epoch = 600 if exp == "b1" else 160
    config = {"rollout_horizon": J.HORIZON} | ({} if exp == "b1" else {"judge_epoch": epoch})
    (root / exp).mkdir(parents=True, exist_ok=True)
    for s in seeds:
        runs = {f"{name}|seed{s}": {"set": name, "seed": s, "by_epoch": {str(epoch): {
            "success": k, "outcomes": [1] * k + [0] * (J.EVAL_N - k)}}} for name, k in counts.items()}
        doc = {"mode": f"{exp}_main", "dataset": J.EXPERIMENTS[exp]["dataset"], "fingerprint": "f" * 16,
               "config": config, "eval_seed": J.EVAL_SEED, "runs": runs}
        (root / exp / f"results_{exp}_main_s{s}.json").write_text(json.dumps(doc), encoding="utf-8")


def test_partial_results_change_nothing(tmp_path):
    _write(tmp_path, "b1", {"curated_150": 40, "random_150": 20, "train": 40}, seeds=(1,))
    assert E.apply_stage2([OLD], tmp_path) == [OLD]
    assert E.apply_stage2([OLD], tmp_path / "none") == [OLD]


def test_square_row_is_replaced_even_when_not_distinct(tmp_path):
    _write(tmp_path, "b1", {"curated_150": 30, "random_150": 30, "train": 60})
    [row] = E.apply_stage2([OLD], tmp_path)
    assert row["conditions"] == {"epoch": 600, "horizon": 500, "eval_n": 100}
    assert row["gain_vs_random"]["verdict"] == "구분 불가" and not row["drop_vs_full"]["confirmed"]
    assert row["previous"]["gain_vs_random"]["diff"] == 0.107 and row["previous"]["conditions"]["horizon"] == 400
    # 지난 +10.7%p는 추천에 쓰지 않는다
    r = E.recommend("square_mh", {"rows": [row]})
    assert r["budget"] is None and "학습 실험을 했지만" in r["reason"] and "실험 결과가 없어" not in r["reason"]
    assert "기본값 150개를 쓰며" in r["reason"]  # 후보 수가 적을 때 바꿔 쓰는 문장


def test_square_invalid_keeps_old_row_with_notice(tmp_path):
    _write(tmp_path, "b1", {"curated_150": 10, "random_150": 5, "train": 10})
    [row] = E.apply_stage2([OLD], tmp_path)
    assert row["experiment"] == OLD["experiment"] and "판정하지 않음" in row["notice"]
    r = E.recommend("square_mh", {"rows": [row]})
    assert r["budget"] == 150 and "판정하지 않음" in r["reason"]


def test_lift_ceiling_row_recommends_by_drop_and_says_so(tmp_path):
    _write(tmp_path, "b2", {"curated_150": 99, "random_150": 97, "train": 99})
    rows = E.apply_stage2([OLD], tmp_path)
    lift = rows[-1]
    assert lift["dataset"] == "lift_mh" and lift["ceiling"] and lift["gain_vs_random"]["verdict"] == "구분 불가"
    r = E.recommend("lift_mh", {"rows": rows})
    assert r["budget"] == 150 and r["basis"] == "drop_vs_full" and "차이를 볼 수 없음" in r["reason"]
    text = P._evidence_text("lift_mh", 150, False, {"rows": rows})
    assert "160 epoch, 시험 500 step" in text and "더 길게 학습했을 때" in text and "더 길게 학습했을 때" in r["reason"]


def test_lift_invalid_makes_no_row(tmp_path):
    _write(tmp_path, "b2", {"curated_150": 5, "random_150": 5, "train": 5})
    assert E.apply_stage2([OLD], tmp_path) == [OLD]


def test_user_result_with_other_length_is_marked(tmp_path):
    _write(tmp_path, "b1", {"curated_150": 40, "random_150": 20, "train": 40})
    [row] = E.apply_stage2([OLD], tmp_path)
    assert "시험 조건이 다름" in JU._shown_row(row, 400)["differs"]
    assert "differs" not in JU._shown_row(row, 500)
    assert "differs" not in JU._shown_row(OLD, 400)
