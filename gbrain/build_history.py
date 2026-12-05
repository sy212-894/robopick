"""gbrain에 넣을 페이지를 만든다 (specs/06_evidence, 6-2). 이력의 숫자는 결과 파일에서만 읽는다.

사용 (저장소 폴더, conda env curation):
  python gbrain/build_history.py --base <10주차 gbrain-import/robopick 폴더>   # gbrain/pages/robopick/에 쓴다 (원본은 읽기만)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "gbrain" / "pages" / "robopick"
LEROBOT_DATE = "2026-12-05"  # lerobot_samples.json에는 시각이 없다 (docs/25_formats.md의 날짜)
DOCS = {  # slug -> (문서, 제목, 날짜)
    "exp-23-baseline": ("23_baseline.md", "1단계 기준 잡기 결과", "2026-12-05"),
    "exp-24-intake": ("24_intake.md", "4단계 접수와 사용자 제어 결과", "2026-12-05"),
    "exp-25-formats": ("25_formats.md", "5단계 새 데이터 형식 결과", "2026-12-05"),
}
NAMES = {"can-mh": "Can MH", "square-mh": "Square MH", "lift-mh": "Lift MH", "transport-mh": "Transport MH",
         "libero-drawer": "LIBERO 서랍 닫기", "lerobot-samples": "LeRobot 표본", "selection-method": "선별 방식",
         "evidence-rule": "판정·근거표 규칙", "robopick": "RoboPick"}


def _load(results: Path, name: str) -> dict:
    return json.loads((results / name).read_text(encoding="utf-8"))


def history(root: Path = ROOT) -> dict[str, list[str]]:
    """페이지 -> 새 이력 줄."""
    results = root / "results"
    out: dict[str, list[str]] = {k: [] for k in ("can-mh", "square-mh", "lift-mh", "transport-mh", "libero-drawer", "lerobot-samples", "robopick")}

    def add(page: str, date: str, doc: str, source: str, text: str) -> None:
        out[page].append(f"- **{date}** | [{DOCS[doc][1]}](robopick/{doc}) — {text} (출처 {source})")

    for ds in ("can_mh", "square_mh", "lift_mh", "transport_mh"):
        src = f"results/selection_quality/{ds}.json"
        d = _load(results, f"selection_quality/{ds}.json")
        for r in d["results"]:
            skill, unskill = r["metrics"]["skilled_rate"], r["metrics"]["unskilled_excluded"]
            add(ds.replace("_", "-"), d["at"][:10], "exp-23-baseline", src,
                f"선별 품질 {r['n_selected']}개: 숙련 선택률 {skill['ours']:.3f} (무작위 95% 지점 {skill['random_p95']:.3f}), "
                f"미숙 제외율 {unskill['ours']:.3f} (95% 지점 {unskill['random_p95']:.3f}), 판정 '{r['verdict']}'. 학습 효과가 아니다")

    b6 = _load(results, "rule_check_b6.json")
    checks = [("can-mh", "", b6["single_arm"]["Can"]), ("square-mh", "", b6["single_arm"]["Square"]),
              ("lift-mh", "", b6["single_arm"]["Lift"]), ("transport-mh", " (두 팔, 주 계산)", b6["transport"]["two_arms"]),
              ("transport-mh", " (첫 번째 팔만, 보조)", b6["transport"]["first_arm_only"])]
    for page, label, c in checks:
        add(page, b6["at"][:10], "exp-25-formats", "results/rule_check_b6.json",
            f"규칙 점검{label}: {c['verdict']}, 순위 상관 {c['score_spearman']:.3f} (95% 구간 {c['ci95'][0]:.3f} ~ {c['ci95'][1]:.3f}). 학습 효과가 아니다")

    name = "lift_mh_0a5014514363053b_confirm_kaggle.json"
    lift = _load(results, name)
    runs = lift["runs"]
    counts = ", ".join(f"{label} {runs[k]['success']}/{runs[k]['rollouts']}"
                       for label, k in (("선별 60개", "curated_60|seed1"), ("선별 150개", "curated_150|seed1"), ("전체", "train|seed1")))
    add("lift-mh", max(r["finished_at"] for r in runs.values())[:10], "exp-24-intake", f"results/{name}",
        f"빠른 확인 1회 (200 epoch, 시드 1, 시험 30번): {counts}. 확인용이며 구분 불가, '근거 없음'은 그대로")

    lib = _load(results, "libero_sample.json")
    sig = lib["signals"]["length"]
    add("libero-drawer", lib["at"][:10], "exp-25-formats", "results/libero_sample.json",
        f"진단: 시범 {lib['n_demos']}개, 길이 {sig['min']:.0f}~{sig['max']:.0f}, 거의 같은 시범 {lib['duplicate_pairs']}쌍 (문턱값은 Can 기준). "
        "참고 순서는 검증하지 않았다")

    for d in _load(results, "lerobot_samples.json").values():
        sig = d["signals"]["length"]
        add("lerobot-samples", LEROBOT_DATE, "exp-25-formats", "results/lerobot_samples.json",
            f"진단 {d['file']}: 에피소드 {d['n_demos']}개 중 {len(d['excluded_motionless'])}개를 움직임이 없어 뺌, "
            f"길이 {sig['min']:.0f}~{sig['max']:.0f}. 참고 순서는 검증하지 않았다")

    name = "eval/results/after2/summary_all.json"
    ev = json.loads((root / name).read_text(encoding="utf-8"))
    m = ev["metrics"]
    add("robopick", ev["at"][:10], "exp-23-baseline", name,
        f"RAGAS ({ev['questions']}문항, {ev['repeats']}회): 충실도 {m['faithfulness']['mean']:.3f}, 답변 관련성 {m['answer_relevancy']['mean']:.3f}, "
        f"맥락 정밀도 {m['context_precision']['mean']:.3f}, 맥락 재현율 {m['context_recall']['mean']:.3f}. 3단계 2차 수정 뒤이며 충실도는 합격 기준 0.928에 미달")
    return out


# 기존 페이지의 '현재 결론'에 덧붙일 줄
CONCLUSIONS = {
    "can-mh": ["- 2026-12-05 추가: 라벨과 비교한 선별 품질에서 무작위보다 숙련 시범을 더 골랐다 (확인용, 학습 효과 아님) ([1단계 기준 잡기 결과](robopick/exp-23-baseline))"],
    "square-mh": ["- 2026-12-05 추가: 새 시험 위치 100회, 학습 시드 3개의 Square 재실험(B1)을 시작했다. 시드가 모두 모이기 전에는 판정하지 않으며, 위의 결론은 그대로다"],
    "lift-mh": ["- 2026-12-05 추가: 빠른 확인 1회(시드 1)를 돌렸고 묶음끼리 구분할 수 없었다. 학습 효과 근거는 여전히 없다. 본 실험(B2)은 진행 중이다 ([4단계 접수와 사용자 제어 결과](robopick/exp-24-intake))"],
}
NEW_PAGES = {
    "transport-mh": ("Transport MH (robomimic 두 팔 옮기기 데이터)", "[transport_mh, Transport, 두 팔 데이터]", [
        "- **지원하지 않음.** 접수에서 선별과 학습 키트를 막는다. 학습 실험이 없다",
        "- 라벨과 비교한 규칙 점검과 선별 품질만 계산했다. 점수가 좋은 시범이 숙련자 시범이라는 데까지이며 학습 효과가 아니다",
        "- 위치 칸의 기준값이 거의 변하지 않아 선별 품질 결과는 사실상 품질 점수의 효과다"]),
    "libero-drawer": ("LIBERO 서랍 닫기 (진단만 하는 형식)", "[LIBERO, libero]", [
        "- **진단과 참고 순서까지.** 추천 개수와 학습 키트를 만들지 않는다",
        "- 참고 순서는 이 데이터에서 검증하지 않았다 (숙련도 라벨과 학습 실험이 없다)",
        "- 표본 한 작업(50개)만 확인했다. 다른 LIBERO 작업까지 같다고 말할 수 없다"]),
    "lerobot-samples": ("LeRobot 표본 (진단만 하는 형식, 관절 기준)", "[LeRobot, lerobot, SO101, SO100]", [
        "- **진단과 참고 순서까지.** 추천 개수와 학습 키트를 만들지 않는다",
        "- 참고 순서는 이 데이터에서 검증하지 않았다. 움직였지만 실패한 기록은 걸러지지 않는다",
        "- 데이터 사이의 값은 비교하지 않는다 (단위를 확인하지 않음)"]),
}


def _related(slug: str, links: list[dict]) -> list[str]:
    targets = [x["to"].split("/")[1] for x in links if x["from"] == f"robopick/{slug}"]
    return ["", "## 관련 페이지", "", "- 프로젝트: [RoboPick](robopick/robopick)"] + [f"- [{NAMES[t]}](robopick/{t})" for t in targets]


def build(base: Path, root: Path = ROOT) -> dict[str, str]:
    """slug -> 페이지 글."""
    hist = history(root)
    links = json.loads((root / "gbrain" / "links.json").read_text(encoding="utf-8"))["links"]
    pages: dict[str, str] = {}
    for slug, (doc, title, date) in DOCS.items():
        body = (root / "docs" / doc).read_text(encoding="utf-8")
        head = f'---\ntitle: "{title} ({date})"\ntype: analysis\ndate: {date}\nsource: curation-agent/docs/{doc}\ntags: [robopick, 실험]\n---\n\n'
        pages[slug] = head + body.rstrip() + "\n" + "\n".join(_related(slug, links)) + "\n"
    for slug in ("can-mh", "square-mh", "lift-mh", "robopick"):
        text = (base / f"{slug}.md").read_text(encoding="utf-8").replace("\r\n", "\n").rstrip()
        if slug in CONCLUSIONS:
            assert text.count("\n## 관련") == 1, slug
            before, after = text.split("\n## 관련")
            text = before.rstrip() + "\n" + "\n".join(CONCLUSIONS[slug]) + "\n\n## 관련" + after
        if slug == "robopick":
            extra = "\n".join(f"- [{NAMES[s]}](robopick/{s}): {kind}" for s, kind in (
                ("transport-mh", "지원하지 않음, 규칙 점검만"), ("libero-drawer", "진단과 참고 순서까지"), ("lerobot-samples", "진단과 참고 순서까지")))
            assert text.count("\n## 방법") == 1
            before, after = text.split("\n## 방법")
            text = before.rstrip() + "\n" + extra + "\n\n## 방법" + after
        if "<!-- timeline -->" not in text:
            text += "\n\n<!-- timeline -->\n\n## Timeline\n"
        pages[slug] = text.rstrip() + "\n" + "\n".join(hist[slug]) + "\n"
    for slug, (title, aliases, conclusion) in NEW_PAGES.items():
        pages[slug] = "\n".join([
            "---", "type: concept", f"title: {title}", f"aliases: {aliases}", "tags: [robopick, 데이터셋]", "---", "",
            f"# {title}", "", "> 값은 저장소의 결과 파일에서 옮겼다.", "", "## 현재 결론", *conclusion, "",
            "## 관련", "- 프로젝트: [RoboPick](robopick/robopick)", "", "<!-- timeline -->", "", "## Timeline", "", *hist[slug]]) + "\n"
    return pages


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--base", type=Path, required=True)
    a = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for slug, text in build(a.base).items():
        (OUT / f"{slug}.md").write_text(text, encoding="utf-8", newline="\n")
        print("written", slug)


if __name__ == "__main__":
    main()
