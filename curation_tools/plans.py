"""선별안(C3): 사람이 개수를 확정할 때 보는 두 표. 몇 개를 고를지, 어떻게 학습할지.

- 선택지는 코드가 만든다: 60개 / 추천 개수(없으면 기본값 150개) / 전체(선별 안 함). 후보보다 많은 선택지는 빼고 겹치면 합친다
- 근거는 근거표(evidence.py)에서만 가져온다. 표에 없는 개수는 "실험 안 함", 실험이 없는 데이터는 "근거 없음"
- 시간은 모두 "예상"이다 (2026-12-05 사용자 결정: 잰 값과 계산한 값을 나누어 표시하지 않는다). 값의 출처:
  Can 정식 25분 = 선별 135 키트 실제 실행(설치 100초 + 학습 487초 + 평가 882초 + 원본 내려받기),
  Can 60개 이하 38분 = 예산 60 2차 실험(35~40분, 성공률이 낮으면 시험마다 제한 시간까지 돌아 평가가 길어진다),
  Square 정식 38분 = 파일럿 측정(400 epoch 학습 8분, 평가 1회 약 11초)으로 600 epoch 학습과 130회 평가를 계산,
  그 밖의 데이터는 Can 값을 쓴다. 빠른 시험과 확인 학습은 평가 횟수와 epoch을 줄인 만큼 계산했다
"""
from __future__ import annotations

from curation_tools import evidence as E
from curation_tools import train_eval as T

SMALL = 60  # 항상 보여 주는 작은 선택지. 이 개수 이하는 평가가 길어질 수 있다
MIN_BUDGET = 10
TIME_NOTE = "시간은 예상이며 실제와 다를 수 있습니다 (Kaggle T4 GPU 기준)."
# (정식, 빠른 시험, 확인 학습) 묶음 하나의 예상 분
# Lift의 확인 학습 7분은 Kaggle T4 실측(설치 포함 3묶음 약 21분, 2026-12-05). 정식·빠른 시험은 재지 않아 Can의 예상을 쓴다
METHOD_MINUTES = {"can": (25, 13, 10), "square": (38, 20, 16), "lift": (25, 13, 7)}
SMALL_FORMAL = {"can": 38, "square": 38, "lift": 38}


def _family(dataset: str) -> str:
    return {"square_mh": "square", "lift_mh": "lift"}.get(dataset, "can")


def method_minutes(dataset: str, budget: int) -> tuple[int, int, int]:
    base = METHOD_MINUTES[_family(dataset)]
    ratio = SMALL_FORMAL[_family(dataset)] / base[0] if budget <= SMALL else 1
    return tuple(round(m * ratio) for m in base)


def formal_minutes(dataset: str, budget: int) -> int:
    return method_minutes(dataset, budget)[0]


def default_budget(dataset: str, n_candidates: int, requested: int = 0, doc: dict | None = None) -> tuple[int, str | None]:
    """확인 카드의 기본 개수. 항상 고를 수 있는 범위(10~후보 수) 안이다. 바꾼 경우 알림 문장을 함께 돌려준다."""
    if requested and MIN_BUDGET <= requested <= n_candidates:
        return requested, None
    base = E.recommend(dataset, doc)["budget"] or E.DEFAULT_BUDGET
    value = min(base, n_candidates)
    if requested:
        return value, f"요청한 {requested}개는 고를 수 있는 범위({MIN_BUDGET}~{n_candidates}개) 밖이라 {value}개를 넣었습니다."
    if value < base:
        return value, f"선별 후보가 {n_candidates}개뿐이라 {value}개를 넣었습니다."
    return value, None


def _pct(rates: dict, role: str) -> str | None:
    r = rates.get(role)
    return f"{r['rate'] * 100:.1f}%" if r else None


def _evidence_text(dataset: str, budget: int, is_all: bool, doc: dict) -> str:
    rows = [r for r in doc["rows"] if r["dataset"] == dataset]
    if is_all:
        full = next((_pct(r["rates"], "train") for r in sorted(rows, key=lambda r: -r["budget"]) if _pct(r["rates"], "train")), None)
        return f"선별 안 함 (비교 기준) · 전체 데이터 성공률 {full}" if full else "선별 안 함 · 근거 없음"
    found = E.lookup(dataset, budget, doc)
    if found["status"] == "tested":
        row = found["rows"][0]
        rates = row["rates"]
        parts = [f"{label} {_pct(rates, role)}" for role, label in (("curated", "선별"), ("random", "무작위"), ("train", "전체"))
                 if _pct(rates, role)]
        cond = row.get("conditions")
        extra = f" ({cond['epoch']} epoch, 시험 {cond['horizon']} step)" if cond else ""
        extra += f" · {row['notice']}" if row.get("notice") else ""
        return "실험함 · 성공률 " + ", ".join(parts) + extra
    return "실험 안 함" if found["status"] == "not_tested" else "근거 없음"


def options(dataset: str, n_candidates: int, doc: dict | None = None) -> list[dict]:
    doc = doc or E.load()
    rec = E.recommend(dataset, doc)["budget"]
    counts = sorted({b for b in (SMALL, rec or E.DEFAULT_BUDGET) if MIN_BUDGET <= b < n_candidates} | {n_candidates})
    out = []
    for b in counts:
        is_all = b == n_candidates
        if is_all:
            label = f"전체 {b}개"
        elif b == rec:
            label = f"{b}개 (추천)"
        elif not rec and b == E.DEFAULT_BUDGET:
            label = f"{b}개 (기본값)"
        else:
            label = f"{b}개"
        out.append({"budget": b, "label": label, "all": is_all, "recommended": b == rec and not is_all,
                    "evidence": _evidence_text(dataset, b, is_all, doc), "minutes": formal_minutes(dataset, b)})
    return out


def options_md(opts: list[dict]) -> str:
    lines = ["**몇 개를 고를지**", "", "| 선별안 | 근거 | 정식 학습 1묶음 예상 시간 |", "|---|---|---|"]
    lines += [f"| {o['label']} | {o['evidence']} | 약 {o['minutes']}분 |" for o in opts]
    return "\n".join(lines)


def methods(dataset: str, budget: int = E.DEFAULT_BUDGET) -> list[dict]:
    c = T.TRAIN_CONFIGS.get(dataset, T.TRAIN_CONFIG)
    epochs, early = c["num_epochs"], c["early_eval_epoch"]
    formal, quick, confirm = method_minutes(dataset, budget)
    rows = [("formal", "정식", epochs, f"{early} epoch에서 30번, 마지막에 100번", formal, "판정에 쓰는 학습"),
            ("quick", "빠른 시험", epochs, "마지막에만 30번", quick, "train_quick.ipynb · 시험이 적어 오차가 큼, 5%p 하락 판정 안 함"),
            ("confirm", "확인 학습", early, "마지막에 30번", confirm, "train_confirm.ipynb · 돌아가는지 확인용, 판정 안 함, 근거 없음")]
    return [{"key": k, "title": t, "epochs": e, "evals": v, "minutes": m, "compare_minutes": m * 3, "note": n}
            for k, t, e, v, m, n in rows]


def methods_md(dataset: str, budget: int) -> str:
    lines = [f"**어떻게 학습할지** ({budget}개 기준)", "",
             "| 방식 | 학습 | 시험 | 1묶음 예상 | 선별·무작위·전체 3묶음 예상 | 비고 |", "|---|---|---|---|---|---|"]
    lines += [f"| {m['title']} | {m['epochs']} epoch | {m['evals']} | 약 {m['minutes']}분 | 약 {m['compare_minutes']}분 | {m['note']} |"
              for m in methods(dataset, budget)]
    small = " 개수가 적으면 성공률이 낮아 시험이 길어질 수 있습니다." if budget <= SMALL else ""
    lines += ["", TIME_NOTE + small + " 확인 학습의 3묶음 시간은 60개·고른 개수·전체 기준이며, 추천 개수가 따로 있으면 묶음이 하나 늘어납니다."]
    note = no_evidence_note(dataset)
    return "\n".join(lines + (["", note] if note else []))


def no_evidence_note(dataset: str, doc: dict | None = None) -> str:
    """학습 실험이 하나도 없는 데이터에 항상 붙이는 안내 (확인 카드, 보고, 키트 사용법)."""
    if any(r["dataset"] == dataset for r in (doc or E.load())["rows"]):
        return ""
    return ("**근거 없음: 이 데이터는 학습 실험이 없습니다.** 먼저 확인 학습 노트북(train_confirm.ipynb)으로 학습이 돌아가는지 확인하세요 "
            "(판정은 하지 않습니다). 시뮬레이터가 없는 실제 로봇 데이터는 성공률을 잴 수 없습니다.")
