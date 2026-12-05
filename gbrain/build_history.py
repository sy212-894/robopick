"""gbrain에 넣을 페이지를 만든다 (specs/06_evidence, 6-2). 이력의 숫자는 결과 파일에서만 읽는다.

사용 (저장소 폴더, conda env curation):
  python gbrain/build_history.py --base <10주차 gbrain-import/robopick 폴더>   # gbrain/pages/robopick/에 쓴다 (원본은 읽기만)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
import judge_stage2  # noqa: E402

OUT = ROOT / "gbrain" / "pages" / "robopick"
LEROBOT_DATE = "2026-12-05"  # lerobot_samples.json에는 시각이 없다 (docs/25_formats.md의 날짜)
DOCS = {  # slug -> (문서, 제목, 날짜)
    "exp-23-baseline": ("23_baseline.md", "1단계 기준 잡기 결과", "2026-12-05"),
    "exp-24-intake": ("24_intake.md", "4단계 접수와 사용자 제어 결과", "2026-12-05"),
    "exp-25-formats": ("25_formats.md", "5단계 새 데이터 형식 결과", "2026-12-05"),
    "exp-26-evidence": ("26_evidence.md", "6단계 근거 반영: Square와 Lift 본 실험 판정", "2026-12-06"),
}
NAMES = {"can-mh": "Can MH", "square-mh": "Square MH", "lift-mh": "Lift MH", "transport-mh": "Transport MH",
         "libero-drawer": "LIBERO 서랍 닫기", "lerobot-samples": "LeRobot 표본", "selection-method": "선별 방식",
         "evidence-rule": "판정·근거표 규칙", "robopick": "RoboPick"}


def _load(results: Path, name: str) -> dict:
    return json.loads((results / name).read_text(encoding="utf-8"))


def main_run(exp: str, root: Path = ROOT) -> dict:
    """본 실험(B1 Square, B2 Lift)의 판정. 숫자는 결과 파일에서 judge_stage2가 계산한다."""
    docs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted((root / "results" / "stage2" / exp).glob("results_*.json"))]
    out = judge_stage2.judge(exp, docs)
    assert out["status"] == "판정", out["status"]
    out["date"] = max(r["finished_at"] for d in docs for r in d["runs"].values())[:10]
    return out


def _judge_text(j: dict) -> str:
    sets = ", ".join(f"{label} {j['pooled'][k]['success']}/{j['pooled'][k]['rollouts']}"
                     for label, k in (("선별 150개", "curated_150"), ("무작위 150개", "random_150"), ("전체", "train")))
    gain, drop = j["criterion1"], j["criterion2"]
    return (f"{sets} ({j['epoch']} epoch, 시험 {j['horizon']} step, 시드 3). 선별 - 무작위 {gain['diff'] * 100:+.1f}%p {gain['result']} "
            f"(95% 구간 {gain['ci95'][0] * 100:+.1f} ~ {gain['ci95'][1] * 100:+.1f}), 전체 - 선별 {drop['diff'] * 100:+.1f}%p {drop['result']} "
            f"(95% 구간 {drop['ci95'][0] * 100:+.1f} ~ {drop['ci95'][1] * 100:+.1f})")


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
    for page, exp, label in (("square-mh", "b1", "B1 재실험"), ("lift-mh", "b2", "B2 본 실험")):  # 가장 나중 날짜라 마지막에 더한다
        j = main_run(exp, root)
        add(page, j["date"], "exp-26-evidence", "results/evidence.json", f"{label} 판정: {_judge_text(j)}")
    return out


# 기존 페이지의 '현재 결론'에 덧붙일 줄
CONCLUSIONS = {
    "can-mh": ["- 2026-12-05 추가: 라벨과 비교한 선별 품질에서 무작위보다 숙련 시범을 더 골랐다 (확인용, 학습 효과 아님) ([1단계 기준 잡기 결과](robopick/exp-23-baseline))"],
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


def square_conclusion(j: dict) -> list[str]:
    """B1 판정이 앞 결론을 바꿨으므로 덧붙이지 않고 다시 쓴다. 앞 결론은 Timeline과 앞 실험 문서에 남는다."""
    return [
        f"- **추천 근거 확인 안 됨.** 기본값 150개를 쓰되 이 개수가 좋다는 근거는 없다 ({j['date']}, [{DOCS['exp-26-evidence'][1]}](robopick/exp-26-evidence))",
        f"- 새 시험 위치의 재실험(B1): {_judge_text(j)}",
        "- 앞선 결과(2026-10-12, 시험 400 step, 50회)의 선별 - 무작위 +10.7%p는 재실험에서 확인되지 않았다. 시험 조건이 달라 합산하지 않고 추천에 쓰지 않는다 ([Square로 일반화](robopick/exp-06-square))",
        "- 규칙 점검: 통과. 품질 점수와 숙련도의 순위 상관 -0.710. 학습 효과가 아니다 ([선별 규칙 점검](robopick/exp-20-rule-check))",
        "- 데이터: 270개(train) / 30개(valid), train 평균 269프레임. Can보다 어려운 과제",
    ]


def lift_conclusion(j: dict) -> list[str]:
    return [
        f"- **추천 개수 150개.** 단, 학습 중간인 160 epoch 한 시점의 결과다 ({j['date']}, [{DOCS['exp-26-evidence'][1]}](robopick/exp-26-evidence))",
        f"- 본 실험(B2): {_judge_text(j)}",
        "- 더 길게 학습했을 때도 선별이 낫다는 근거는 아니다. 200 epoch의 파일럿과 확인 학습(시드 1)에서는 차이가 보이지 않았다 ([4단계 접수와 사용자 제어 결과](robopick/exp-24-intake))",
        "- 데이터: 270개(train) / 30개(valid). Can, Square보다 쉬운 작업",
    ]


def _related(slug: str, links: list[dict]) -> list[str]:
    mine = [x for x in links if x["from"] == f"robopick/{slug}"]
    targets = [x["to"].split("/")[1] for x in mine if x["type"] != "supersedes"]
    older = [x["to"] for x in mine if x["type"] == "supersedes"]
    return (["", "## 관련 페이지", "", "- 프로젝트: [RoboPick](robopick/robopick)"] + [f"- [{NAMES[t]}](robopick/{t})" for t in targets]
            + [f"- 판정을 바꾼 앞 실험: [Square로 일반화]({t})" for t in older])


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
        rewrite = {"square-mh": (square_conclusion, "b1"), "lift-mh": (lift_conclusion, "b2")}
        if slug in rewrite:
            make, exp = rewrite[slug]
            assert text.count("## 현재 결론\n") == 1 and text.count("\n## 관련") == 1
            head, rest = text.split("## 현재 결론\n")
            text = head + "## 현재 결론\n" + "\n".join(make(main_run(exp, root))) + "\n\n## 관련" + rest.split("\n## 관련")[1]
        if slug == "robopick":
            old = "- [Square MH](robopick/square-mh): 보조 근거, 추천 150개"
            assert text.count(old) == 1
            text = text.replace(old, "- [Square MH](robopick/square-mh): 추천 근거 확인 안 됨 (2026-12-06 재실험에서 구분 불가)")
            lift = [l for l in text.split("\n") if l.startswith("- [Lift MH](robopick/lift-mh)")]
            assert len(lift) == 1, lift
            text = text.replace(lift[0], "- [Lift MH](robopick/lift-mh): 추천 150개 (2026-12-06 본 실험, 160 epoch 시점)")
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
