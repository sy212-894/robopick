"""gbrain/links.json의 관계를 그대로 넣고 대조한다. 문장에서 추측해 만들지 않는다.

사용: python gbrain/apply_links.py          # 넣고 대조
      python gbrain/apply_links.py --check  # 대조만
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

TABLE = Path(__file__).resolve().parent / "links.json"
SOURCE = "links-table"


def gbrain(*args: str) -> str:
    exe = shutil.which("gbrain") or str(Path(os.path.expanduser("~")) / ".bun" / "bin" / "gbrain.exe")
    r = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if r.returncode:
        raise RuntimeError(f"gbrain {' '.join(args)} 실패: {r.stderr[-600:]}")
    return r.stdout


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    links = json.loads(TABLE.read_text(encoding="utf-8"))["links"]
    if not a.check:
        for x in links:
            gbrain("link", x["from"], x["to"], "--link-type", x["type"], "--link-source", SOURCE)
        print("넣음", len(links))
    bad = 0
    for target, kind in sorted({(x["to"], x["type"]) for x in links}):
        out = gbrain("graph-query", target, "--type", kind, "--direction", "in", "--depth", "1")
        got = {w for line in out.splitlines() if f"--{kind}--" in line for w in line.split() if w.startswith("robopick/")}
        want = {x["from"] for x in links if x["to"] == target and x["type"] == kind}
        ok = got == want
        bad += not ok
        print("일치" if ok else "다름", target, kind, f"{len(got)}/{len(want)}", "" if ok else f"빠짐 {sorted(want - got)} 더 있음 {sorted(got - want)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
