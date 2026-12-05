"""C2 준비: 지원하지 않는 입력 5종(U1~U5)의 시험 파일을 만들고 지금은 어떻게 처리되는지 기록한다 (수정 전).

시험 파일은 Lift MH의 앞 20개 시범 복사본에서 항목을 바꾸거나 빼서 만들고, 저장소 밖(C:/curation-data/test_inputs)에 둔다.
확인하는 곳: 웹 업로드(/api/data) -> analyze_data의 분석 -> select_demos의 선별. Dify와 LLM은 부르지 않는다.

사용 (curation-agent 폴더, conda env curation): python -m analysis.unsupported_inputs
"""
from __future__ import annotations

import dataclasses
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

import h5py
import numpy as np
from starlette.testclient import TestClient

from curation_tools import analyze as A
from curation_tools import select_demos as S
from webapi import app as web

SOURCE = Path("C:/curation-data/raw/lift_mh_low_dim.hdf5")
OUT = Path("C:/curation-data/test_inputs")
RESULTS = Path(__file__).resolve().parent.parent / "results" / "unsupported_inputs"
N = 20


def base_copy(src: Path, dst: Path, n: int = N) -> Path:
    """앞 n개 시범과 data 속성, 그 시범만 남긴 mask를 복사한다."""
    with h5py.File(src, "r") as a, h5py.File(dst, "w") as b:
        data = b.create_group("data")
        for k, v in a["data"].attrs.items():
            data.attrs[k] = v
        names = sorted(a["data"], key=lambda s: int(s.split("_")[1]))[:n]
        for name in names:
            a.copy(a["data"][name], data, name)
        mask = b.create_group("mask")
        for key in a.get("mask", {}):
            keep = [x for x in a["mask"][key][()] if x.decode() in names]
            mask.create_dataset(key, data=np.array(keep, dtype="S16"))
    return dst


def _env(f: h5py.File, **changes) -> None:
    env = json.loads(f["data"].attrs["env_args"])
    env["env_kwargs"].update(changes)
    f["data"].attrs["env_args"] = json.dumps(env)


def other_robot(f):
    _env(f, robots=["Sawyer"])


def images_only(f):
    for d in f["data"].values():
        del d["obs/object"], d["obs/robot0_eef_pos"]
        d["obs"].create_dataset("agentview_image", data=np.zeros((int(d.attrs["num_samples"]), 8, 8, 3), np.uint8))


def no_actions(f):
    for d in f["data"].values():
        del d["actions"]


def no_env_args(f):
    del f["data"].attrs["env_args"]


def no_num_samples(f):
    for d in f["data"].values():
        del d.attrs["num_samples"]


def two_arms(f):
    for d in f["data"].values():
        a = d["actions"][()]
        del d["actions"]
        d.create_dataset("actions", data=np.concatenate([a, a], axis=1))


EDITS = [("U1", "Panda가 아닌 로봇", "u1_sawyer.hdf5", other_robot),
         ("U2", "이미지만 있고 상태 값이 없음", "u2_images_only.hdf5", images_only),
         ("U3a", "actions가 없음", "u3_no_actions.hdf5", no_actions),
         ("U3b", "env_args가 없음", "u3_no_env_args.hdf5", no_env_args),
         ("U3c", "num_samples가 없음", "u3_no_num_samples.hdf5", no_num_samples),
         ("U4", "행동이 14차원 (두 팔)", "u4_two_arms.hdf5", two_arms)]


def make_files(source: Path = SOURCE, out: Path = OUT) -> list[tuple[str, str, Path]]:
    out.mkdir(parents=True, exist_ok=True)
    made = []
    for uid, label, name, edit in EDITS:
        path = base_copy(source, out / name)
        with h5py.File(path, "a") as f:
            edit(f)
        made.append((uid, label, path))
    csv = out / "u5_table.hdf5"
    csv.write_text("t,x,y\n0,0.1,0.2\n", encoding="utf-8")
    other = out / "u5_other_hdf5.hdf5"
    with h5py.File(other, "w") as f:
        f.create_dataset("observations/qpos", data=np.zeros((10, 7)))
    arc = out / "u5_archive.zip"
    with zipfile.ZipFile(arc, "w") as z:
        z.writestr("a.txt", "x")
    return made + [("U5a", "HDF5가 아닌 내용 (csv를 .hdf5로)", csv), ("U5b", "data 그룹이 없는 HDF5", other),
                   ("U5c", "zip 파일", arc)]


def short(e: Exception) -> str:
    return f"{type(e).__name__}: {str(e)[:160]}"


def probe(path: Path, work: Path) -> dict:
    r = TestClient(web.app).post("/api/data", params={"name": path.name}, content=path.read_bytes())
    row = {"upload": "받음" if r.status_code == 200 else f"거절: {r.json().get('detail', '')[:120]}"}
    if r.status_code != 200:
        return {**row, "analyze": "-", "select": "-", "stopped_before_selection": True}
    try:
        out = A.run(path, out_root=work, run_id="a-" + path.stem)
        row["analyze"] = "통과"
    except Exception as e:  # 지금 어떤 오류가 나는지가 기록 대상이다
        return {**row, "analyze": short(e), "select": "-", "stopped_before_selection": True}
    try:
        res = S.select(json.loads((out / "analysis.json").read_text(encoding="utf-8")), budget=10)
        row["select"] = f"통과 (선별 {len(res['selected_ids'])}개)"
        row["stopped_before_selection"] = False
    except Exception as e:
        row["select"] = short(e)
        row["stopped_before_selection"] = True
    return row


def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="unsupported_"))
    original = web.settings
    web.settings = dataclasses.replace(original, upload_root=work / "uploads")  # 실제 업로드 폴더를 건드리지 않는다
    try:
        rows = [{"id": uid, "input": label, "file": path.name, **probe(path, work)} for uid, label, path in make_files()]
    finally:
        web.settings = original
        shutil.rmtree(work, ignore_errors=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "before.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cell = lambda s: s.replace("|", "/").replace("\n", " ")
    table = ["# 지원하지 않는 입력의 지금 동작 (C2 수정 전)", "",
             "실행: `python -m analysis.unsupported_inputs`. 시험 파일은 Lift MH 앞 20개 시범을 바꿔 만들었다.", "",
             "| 번호 | 입력 | 업로드 | 분석 | 선별 |", "|---|---|---|---|---|"]
    table += [f"| {r['id']} | {r['input']} | {cell(r['upload'])} | {cell(r['analyze'])} | {cell(r['select'])} |" for r in rows]
    (RESULTS / "before.md").write_text("\n".join(table) + "\n", encoding="utf-8")
    print("\n".join(table))


if __name__ == "__main__":
    main()
