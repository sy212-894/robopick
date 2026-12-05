"""리서처의 근거 JSON (specs/07_memory, 7-2): 데이터셋의 수치와 출처를 모은다. 8단계의 리서처가 부른다.

- 수치와 추천은 근거표(results/evidence.json)와 evidence.recommend()에서만 가져온다
- gbrain에서는 출처만 가져온다: tests_dataset으로 이어진 실험 페이지, 이력의 날짜·페이지·출처 파일. 이력의 글(숫자가 들어 있다)은 옮기지 않는다
- gbrain의 로컬 데이터베이스는 한 번에 한 프로그램만 연다. Hermes 게이트웨이가 잡고 있으면 마지막으로 읽어 둔 사본을 쓰고 그렇게 적는다.
  사본도 없으면 "출처 점검 불가". 어느 경우든 수치는 그대로 낸다
- 로컬에서만 돈다. gbrain think, LLM, 외부 API를 부르지 않는다

사본 새로 만들기 (게이트웨이를 끈 상태에서): python -m curation_tools.research --refresh
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Callable

from curation_tools import evidence as E

SNAPSHOT = Path("C:/curation-data/gbrain_index.json")
GBRAIN = os.environ.get("GBRAIN_BIN") or str(Path.home() / ".bun" / "bin" / "gbrain.exe")
PAGES = {"can_mh": "robopick/can-mh", "square_mh": "robopick/square-mh", "lift_mh": "robopick/lift-mh",
         "transport_mh": "robopick/transport-mh", "libero_drawer": "robopick/libero-drawer",
         "lerobot_samples": "robopick/lerobot-samples"}


class GbrainUnavailable(Exception):
    pass


def _run(args: list[str]) -> str:
    try:
        p = subprocess.run([GBRAIN, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise GbrainUnavailable(f"gbrain을 실행하지 못함 ({type(e).__name__})") from e
    if p.returncode != 0:
        err = (p.stderr or "") + (p.stdout or "")
        code = re.search(r"Error \[(\w+)\]", err)
        why = "다른 프로그램이 gbrain을 사용 중" if "pglite_busy" in err else f"gbrain 오류 ({code[1] if code else p.returncode})"
        raise GbrainUnavailable(why)
    return p.stdout


def read_page_sources(slug: str, run: Callable[[list[str]], str] = _run) -> dict:
    """한 데이터셋 페이지의 출처. gbrain의 글은 가져오지 않는다."""
    graph = run(["graph-query", slug, "--type", "tests_dataset", "--direction", "in", "--depth", "1"])
    experiments = sorted(set(re.findall(r"<-tests_dataset--\s+(\S+)", graph)))
    out = run(["timeline", slug, "--limit", "200", "--json"])
    try:
        entries = json.loads(out[out.index("["):])
    except ValueError as e:
        raise GbrainUnavailable("gbrain 이력의 형식을 읽지 못함") from e
    history = []
    for x in entries:
        page = re.search(r"\((robopick/[\w-]+)\)", x.get("source") or "")
        file = re.search(r"\(출처 ([^()]+)\)", x.get("summary") or "")
        history.append({"date": (x.get("date") or "")[:10], "page": page[1] if page else None, "file": file[1] if file else None})
    history.sort(key=lambda h: (h["date"], h["page"] or "", h["file"] or ""))
    return {"page": slug, "experiments": experiments, "history": history}


def _load_snapshot(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"pages": {}}


def _store(path: Path, slug: str, found: dict, at: str) -> None:
    doc = _load_snapshot(path)
    doc["pages"][slug] = {**found, "read_at": at}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


def sources(dataset: str, run: Callable[[list[str]], str] = _run, snapshot: Path = SNAPSHOT) -> dict:
    slug = PAGES[dataset]
    now = dt.datetime.now().isoformat(timespec="seconds")
    try:
        found = read_page_sources(slug, run)
    except GbrainUnavailable as e:
        old = _load_snapshot(snapshot)["pages"].get(slug)
        if old:
            return {"status": "사본", "note": f"{e}: {old['read_at']}에 읽어 둔 사본", **old}
        return {"status": "출처 점검 불가", "note": str(e), "page": slug, "experiments": [], "history": []}
    _store(snapshot, slug, found, now)
    return {"status": "직접 읽음", "note": None, **found, "read_at": now}


def numbers(dataset: str, doc: dict | None = None) -> dict:
    """근거표의 행과 추천. 여기서 새로 계산하지 않는다."""
    doc = doc or E.load()
    rows = [{k: r[k] for k in ("budget", "experiment", "source", "rates", "gain_vs_random", "drop_vs_full",
                              "conditions", "previous", "notice") if r.get(k) is not None}
            for r in sorted((r for r in doc["rows"] if r["dataset"] == dataset), key=lambda r: r["budget"])]
    rec = E.recommend(dataset, doc)
    status = "근거 없음" if not rows else ("근거 있음" if rec["budget"] else "추천 근거 확인 안 됨")
    return {"status": status, "recommend": {k: rec[k] for k in ("budget", "basis", "reason")}, "rows": rows,
            "table_built_at": doc.get("built_at")}


def research(dataset: str, run: Callable[[list[str]], str] = _run, snapshot: Path = SNAPSHOT, doc: dict | None = None) -> dict:
    if dataset not in PAGES:
        raise ValueError(f"근거를 찾을 수 있는 데이터가 아니다. 가능한 이름: {', '.join(PAGES)}")
    n, s = numbers(dataset, doc), sources(dataset, run, snapshot)
    gaps = []
    if not n["rows"]:
        gaps.append("이 데이터는 근거표에 학습 실험 행이 없다")
    if s["status"] == "출처 점검 불가":
        gaps.append(f"출처를 확인하지 못했다: {s['note']}")
    elif not s["experiments"]:
        gaps.append("gbrain에 이 데이터를 시험한 실험 페이지가 이어져 있지 않다")
    return {"dataset": dataset, "evidence": n, "sources": s, "gaps": gaps,
            "rule": "수치는 근거표와 판정 코드의 것이고, gbrain은 출처만 알려 준다"}


def main() -> None:
    import argparse
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("dataset", nargs="?")
    p.add_argument("--refresh", action="store_true", help="모든 데이터셋 페이지를 gbrain에서 읽어 사본을 새로 만든다")
    p.add_argument("--out", type=Path, help="근거 JSON을 저장할 폴더 (모든 데이터셋)")
    a = p.parse_args()
    if a.refresh:
        for name in PAGES:
            s = sources(name)
            print(name, s["status"], f"실험 {len(s['experiments'])}", f"이력 {len(s['history'])}")
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        for name in PAGES:
            r = research(name)
            (a.out / f"{name}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
            print(name, r["evidence"]["status"], "/", r["sources"]["status"])
    if a.dataset:
        print(json.dumps(research(a.dataset), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
