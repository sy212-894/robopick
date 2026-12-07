"""지난 실험·점검 기록: 웹의 개수 확인 카드와 "지난 실험" 질문에 보여 준다.

- 어떤 기록이 어느 데이터에 이어지는지는 gbrain에서 읽어 둔 사본(research.SNAPSHOT)만 본다.
  gbrain을 바로 부르지 않아 데이터베이스 잠금이나 지연이 없다. 사본 새로 만들기: python -m curation_tools.research --refresh
- 기록의 이름은 아래 TITLES, 날짜는 gbrain 이력의 날짜다. 성공률 같은 수치는 담지 않는다
- 추천 개수만 근거표(evidence.recommend)에서 가져온다
"""
from __future__ import annotations

import re
from pathlib import Path

from curation_tools import evidence as E
from curation_tools import research as RS

NAMES = {"can_mh": "Can", "square_mh": "Square", "lift_mh": "Lift", "transport_mh": "Transport",
         "libero_drawer": "LIBERO 서랍 닫기", "lerobot_samples": "LeRobot 표본"}
ALIASES = {"can_mh": r"(?<![a-z])can(?![a-z])|캔", "square_mh": r"square|스퀘어", "lift_mh": r"lift|리프트",
           "transport_mh": r"transport|트랜스포트", "libero_drawer": r"libero|리베로", "lerobot_samples": r"lerobot|르로봇"}
# 문서 번호 → (보여 줄 이름, 이력에 날짜가 없을 때 쓸 날짜)
TITLES = {
    "01": ("데이터 진단 도구 확인", "2026-10-11"), "02": ("선별 도구 확인", "2026-10-11"),
    "05": ("Can 학습·평가", "2026-10-12"), "06": ("Square 학습 확인", "2026-10-12"),
    "09": ("Can 135개 학습 실험", "2026-10-13"), "10": ("결과의 한계 점검", "2026-10-13"),
    "11": ("Can 학습 시드 4·5 추가", "2026-10-13"), "12": ("Can 60개 학습 실험", "2026-10-13"),
    "14": ("근거표와 추천 개수 정리", "2026-10-17"), "16": ("학습 키트와 결과 판정 확인", "2026-10-17"),
    "19": ("다른 데이터와 사용자 파일 점검", "2026-10-17"), "20": ("선별 규칙 점검", "2026-10-17"),
    "21": ("실패 상황 점검", "2026-10-17"), "23": ("선별 품질 측정", "2026-12-05"),
    "24": ("접수 점검과 사용자 제어 확인", "2026-12-05"), "25": ("새 데이터 형식 진단", "2026-12-05"),
    "26": ("Square·Lift 학습 실험 결과 반영", "2026-12-06"),
}
NOTE = "기록이 있다는 뜻이며, 선별 효과가 확인됐다는 뜻은 아닙니다."
NO_RECORD = "이 데이터로 남긴 실험 기록이 없습니다. 학습 키트의 비교 노트북으로 직접 확인할 수 있습니다."


def history(dataset: str, snapshot: Path | None = None) -> dict:
    """데이터 하나의 기록. status: ok(기록 있음) / none(기록 없음) / unavailable(사본을 읽지 못함)."""
    base = {"dataset": dataset, "label": NAMES.get(dataset, dataset), "items": [], "read_at": None}
    if dataset not in NAMES:
        return {**base, "status": "none"}
    page = RS._load_snapshot(snapshot or RS.SNAPSHOT)["pages"].get(RS.PAGES[dataset])
    if page is None:
        return {**base, "status": "unavailable"}
    dates: dict[str, str] = {}
    for h in page.get("history") or []:
        if h.get("page") and h.get("date"):
            dates[h["page"]] = max(h["date"], dates.get(h["page"], ""))
    items = []
    for slug in page.get("experiments") or []:
        m = re.search(r"exp-(\d+)-", slug)
        title, day = TITLES.get(m[1] if m else "", (slug.split("/")[-1], ""))
        items.append({"date": dates.get(slug) or day, "title": title})
    items.sort(key=lambda x: (x["date"], x["title"]), reverse=True)
    return {**base, "status": "ok" if items else "none", "items": items, "read_at": page.get("read_at")}


def find_dataset(query: str) -> str | None:
    q = (query or "").lower()
    return next((name for name, pattern in ALIASES.items() if re.search(pattern, q)), None)


def answer_md(query: str, snapshot: Path | None = None, doc: dict | None = None) -> str:
    """"지난 실험" 질문의 답. LLM을 거치지 않는다."""
    dataset = find_dataset(query)
    if not dataset:
        return ("어느 데이터의 기록을 볼지 데이터 이름을 함께 적어 주세요. 기록을 찾을 수 있는 데이터: "
                + ", ".join(NAMES.values()) + "\n\n예: \"Can으로 지난 실험 뭐 했어?\"")
    h = history(dataset, snapshot)
    if h["status"] == "unavailable":
        return "지난 실험 기록을 읽지 못했습니다."
    if h["status"] == "none":
        return NO_RECORD
    rec = E.recommend(dataset, doc or E.load())
    lines = [f"## {h['label']} 데이터의 실험·점검 기록 {len(h['items'])}건", ""]
    lines += [f"- {x['date']} · {x['title']}" for x in h["items"]]
    lines += ["", f"근거표의 추천 개수: {rec['budget']}개" if rec["budget"] else "학습으로 확인한 추천 개수는 없습니다.",
              "", f"{NOTE} (출처: gbrain)"]
    return "\n".join(lines)
