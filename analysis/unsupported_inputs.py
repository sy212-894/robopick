"""C2 준비: 지원하지 않는 입력 5종(U1~U5)의 시험 파일을 만들고 지금은 어떻게 처리되는지 기록한다 (수정 전).

시험 파일은 Lift MH의 앞 20개 시범 복사본에서 항목을 바꾸거나 빼서 만들고, 저장소 밖(C:/curation-data/test_inputs)에 둔다.
확인하는 곳: 웹 업로드(/api/data) -> analyze_data의 분석 -> select_demos의 선별. Dify와 LLM은 부르지 않는다.

사용 (curation-agent 폴더, conda env curation):
  python -m analysis.unsupported_inputs --before   수정 전 동작 (분석·선별 함수를 직접 부름). before.md는 접수 점검 전의 기록이다
  python -m analysis.unsupported_inputs            수정 후: 켜져 있는 중계 서버(8900)와 게시된 Dify로 올리기와 대화까지 (after.md)
"""
from __future__ import annotations

import dataclasses
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import h5py
import httpx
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


def no_training_obs(f):
    """분석은 읽지 않지만 학습 키트의 학습에 필요한 값 (2026-12-05 명세 작성 중 발견, U3d)."""
    for d in f["data"].values():
        del d["obs/robot0_eef_quat"], d["obs/robot0_gripper_qpos"]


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
         ("U3d", "학습에 필요한 팔 끝 회전·그리퍼 값이 없음", "u3_no_training_obs.hdf5", no_training_obs),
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


BLOCK_TITLE = "## 이 데이터는 선별할 수 없습니다"
RELAY = "http://127.0.0.1:8900"
EVENTS = Path("C:/curation-data/logs/events.jsonl")


def chat(file_name: str, client: httpx.Client) -> dict:
    """게시된 흐름에 선별을 요청하고, 답과 그 대화에서 부른 도구를 돌려준다."""
    answer, sid, paused = "", None, False
    with client.stream("POST", f"{RELAY}/api/chat", json={"query": f"내 파일 {file_name}에서 학습할 시범 골라줘"}) as r:
        for line in r.iter_lines():
            if not line.startswith("data:"):
                continue
            e = json.loads(line[5:])
            sid = e.get("conversation_id") or sid
            paused = paused or e.get("event") == "human_input_required"
            if e.get("event") == "message":
                answer += e.get("answer", "")
    events = [json.loads(x) for x in EVENTS.read_text(encoding="utf-8").splitlines()]
    tools = [x["tool"] for x in events if x.get("session_id") == sid and x.get("event") == "tool_end"]
    return {"session_id": sid, "answer": answer, "paused": paused, "tools": tools,
            "intake": [x["codes"] for x in events if x.get("session_id") == sid and x.get("event") == "intake"]}


def after() -> None:
    rows = []
    with httpx.Client(timeout=200) as client:
        for uid, label, path in make_files():
            r = client.post(f"{RELAY}/api/data", params={"name": path.name}, content=path.read_bytes())
            body = r.json()
            if r.status_code != 200:  # 올리기에서 거절 (대화로 갈 수 없음)
                rows.append({"id": uid, "input": label, "upload": f"거절: {body['detail']}", "chat": None, "stopped": "대안" in body["detail"]})
                continue
            sup = body["support"]
            c = chat(body["file_name"], client)
            stopped = (not sup["supported"] and c["answer"].startswith(BLOCK_TITLE) and not c["paused"]
                       and not {"select_demos", "build_kit"} & set(c["tools"]))
            rows.append({"id": uid, "input": label, "upload": " / ".join(f"{p['reason']} (대안: {p['alternative']})" for p in sup["problems"]),
                         "chat": c, "stopped": stopped})
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "after.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cell = lambda s: s.replace("|", "/").replace("\n", " ")
    n = sum(r["stopped"] for r in rows)
    table = ["# 지원하지 않는 입력의 동작 (C2 수정 후)", "",
             "실행: `python -m analysis.unsupported_inputs` (켜져 있는 중계 서버와 게시된 Dify). 시험 파일은 Lift MH 앞 20개 시범을 바꿔 만들었다.", "",
             f"**선별 전에 이유와 대안과 함께 막힌 입력: {len(rows)}개 중 {n}개**", "",
             "| 번호 | 입력 | 올리기에서 보이는 안내 | 대화의 답 | 부른 도구 | 막힘 |", "|---|---|---|---|---|---|"]
    for r in rows:
        c = r["chat"]
        said = "(올리기에서 거절)" if c is None else ("접수 점검의 안내 그대로" if c["answer"].startswith(BLOCK_TITLE) else cell(c["answer"][:120]))
        tools = "-" if c is None else ", ".join(c["tools"])
        table.append(f"| {r['id']} | {r['input']} | {cell(r['upload'])} | {said} | {tools} | {'예' if r['stopped'] else '아니오'} |")
    table += ["", "## 읽는 법", "- 수정 전은 [before.md](before.md). U3d는 명세를 쓰면서 찾은 입력이라 before.md에는 없다",
              "- 대화의 도구 이름은 실행 기록(events.jsonl)에서 읽었다. `select_demos`, `build_kit`이 있으면 막힘이 아니다"]
    (RESULTS / "after.md").write_text("\n".join(table) + "\n", encoding="utf-8")
    print("\n".join(table))


def before() -> None:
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
    before() if "--before" in sys.argv[1:] else after()
