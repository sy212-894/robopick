"""중계 서버 (Starlette). 화면(web/)이 부르는 /api를 Dify 앱 API·MCP 도구 서버·결과 파일로 잇는다.

실행: python -m webapi  (curation-agent 폴더에서, conda env curation) → http://127.0.0.1:8900
개발 중 화면은 web/에서 npm run dev (http://localhost:5173, /api는 이 서버로 넘어옴)

API
  GET  /api/public                 공개 모드 여부, 접속 코드를 입력했는지 (공개 모드에서만 의미가 있다)
  POST /api/login                  {code} → 공개 모드의 접속 코드 확인 후 쿠키 설정
  GET  /api/health                 Dify(키 확인 포함)·도구 서버 연결 상태
  GET  /api/support                지원 범위 (첫 화면의 표, 접수 점검과 같은 파일)
  GET  /api/formats, /api/formats/{id}  진단만 하는 새 형식(LIBERO, LeRobot)의 목록과 진단
  POST /api/chat                   {query, conversation_id?} → Dify 이벤트 실시간 흐름 (SSE)
  POST /api/approve                {form_token, action, workflow_run_id, conversation_id, inputs?} → 이어지는 흐름 + final_message
  POST /api/stop                   {task_id, conversation_id} → 중지를 기록하고 Dify 실행을 멈춘다
  GET  /api/message/{대화ID}        마지막 메시지 (답변, 사용량, 근거 문서)
  GET  /api/runs                   실행 기록 목록 (events.jsonl, 대화별 요약)
  GET  /api/runs/{대화ID}           대화의 이벤트 (?download=1이면 원본 JSON 파일로)
  POST /api/check/{대화ID}          보고 수치 검사 {answer?}. 없으면 Dify에서 마지막 답변을 가져와 검사
  GET  /api/results                Can 150 / Can 135 / Square 결과와 판정
  GET  /api/overview               소개 페이지 데이터 (산점도, 품질 신호, 구성)
  GET  /api/docs, /api/docs/{파일}   근거 문서 목록, 원문 링크와 전체 내용
  GET  /api/kit/{실행ID}/{파일}       학습 키트 파일 내려받기 (노트북 2종, 학습 설정, 사용법, 고른 데이터 파일)
  POST /api/preview                 {conversation_id, run_id, budget, weights} → 기본 가중치와 비교해 바뀌는 시범 수 (저장 안 함)
  POST /api/results/{대화ID}         학습 결과 파일(JSON 본문)을 올려 판정 (선별 효과 판정 또는 결과 확인)
  POST /api/data?name=<파일>.hdf5     사용자 시범 데이터 올리기 (robomimic hdf5, 2GB 이하) → 도구가 쓸 파일 이름과 접수 점검 결과
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import re

import httpx
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route
from starlette.staticfiles import StaticFiles

from curation_tools import formats, history, intake, judge
from curation_tools import select_demos
from webapi import data, dify
from webapi.guard import Guard
from webapi.config import Settings, load

settings: Settings = load()

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


def _no_key() -> JSONResponse:
    return JSONResponse({"detail": "Dify API 키가 없습니다 (webapi/.env의 DIFY_API_KEY)"}, status_code=503)


async def _check_dify() -> dict:
    """Dify에 닿는지, 그리고 API 키가 맞는지 본다 (/v1/info는 키가 맞아야 200)."""
    if not settings.dify_api_key:
        return {"ok": False, "detail": "API 키 없음 (webapi/.env의 DIFY_API_KEY)"}
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            r = await c.get(f"{settings.dify_api_base}/info", headers={"Authorization": f"Bearer {settings.dify_api_key}"})
        if r.status_code == 200:
            return {"ok": True, "detail": r.json().get("name", "연결됨")}
        if r.status_code == 401:
            return {"ok": False, "detail": "API 키가 맞지 않음"}
        return {"ok": False, "detail": f"Dify 응답 {r.status_code}"}
    except httpx.HTTPError as e:
        return {"ok": False, "detail": f"Dify에 연결할 수 없음 ({type(e).__name__})"}


async def _check_tools() -> dict:
    """MCP 도구 서버 포트가 열려 있는지 본다."""
    try:
        _, w = await asyncio.wait_for(asyncio.open_connection(settings.tools_host, settings.tools_port), timeout=2)
        w.close()
        await w.wait_closed()
        return {"ok": True, "detail": f"{settings.tools_host}:{settings.tools_port}"}
    except (OSError, asyncio.TimeoutError):
        return {"ok": False, "detail": f"{settings.tools_host}:{settings.tools_port} 응답 없음"}


async def health(request: Request) -> JSONResponse:
    d, t = await asyncio.gather(_check_dify(), _check_tools())
    return JSONResponse({"dify": d, "tools": t})


async def public(request: Request) -> JSONResponse:
    """공개 모드가 아닐 때의 답. 공개 모드에서는 Guard가 먼저 답한다."""
    return JSONResponse({"public": False})


async def _body(request: Request) -> dict:
    try:
        b = await request.json()
        return b if isinstance(b, dict) else {}
    except (json.JSONDecodeError, UnicodeDecodeError):  # UTF-8이 아닌 본문도 빈 요청으로 본다 (500 대신 400)
        return {}


async def chat(request: Request):
    if not settings.dify_api_key:
        return _no_key()
    b = await _body(request)
    query = (b.get("query") or "").strip()
    if not query:
        return JSONResponse({"detail": "query가 비었습니다"}, status_code=400)
    stream = dify.chat_stream(settings.dify_api_base, settings.dify_api_key, query, b.get("conversation_id") or "")
    return StreamingResponse(_with_evidence(stream), media_type="text/event-stream", headers=SSE_HEADERS)


async def _with_evidence(stream):
    """Dify 흐름을 그대로 넘기면서, 근거를 합치는 노드가 끝나면 화면용 evidence 이벤트를 하나 더 보낸다."""
    async for ev in stream:
        yield ev
        try:
            e = json.loads(ev.decode("utf-8")[5:])
        except (ValueError, UnicodeDecodeError):
            continue
        d = e.get("data") or {}
        out = d.get("outputs") or {}
        # 검색을 두 번 하므로, 합치는 노드("근거 정리")가 모델에 넘긴 조각을 화면에 보여준다
        if e.get("event") == "node_finished" and d.get("node_id") == "ctx" and "chunks" in out:
            yield dify.sse({"event": "evidence", "docs": data.evidence({"result": out["chunks"]}, settings.kb_dir)})


async def approve(request: Request):
    if not settings.dify_api_key:
        return _no_key()
    b = await _body(request)
    # 사람 확인 카드의 버튼 이름(action)과 입력칸 값(inputs, 예: 고를 개수)을 그대로 Dify 양식에 넘긴다
    inputs = b.get("inputs") or {}
    if (not isinstance(b.get("action"), str) or not b.get("form_token") or not b.get("workflow_run_id")
            or not isinstance(inputs, dict) or not all(isinstance(v, str) and len(v) <= 200 for v in inputs.values())):
        return JSONResponse({"detail": "form_token, workflow_run_id, action, inputs(문자열 값)가 필요합니다"}, status_code=400)
    # 가중치 칸이 생기기 전의 화면이 열려 있으면 weights를 보내지 않아 Dify가 거절한다. 그 화면에는 바꿀 칸이 없으므로 기본값을 넣는다
    if "budget" in inputs and not inputs.get("weights"):
        inputs = {**inputs, "weights": "1,1,1,1"}
    stream = dify.approve_stream(settings.dify_api_base, settings.dify_api_key, b["form_token"], b["action"],
                                 b["workflow_run_id"], b.get("conversation_id") or "", inputs)
    return StreamingResponse(stream, media_type="text/event-stream", headers=SSE_HEADERS)


async def stop(request: Request):
    """실행 중지. 먼저 기록해 도구 서버가 새 선별·키트를 막게 하고, 그다음 Dify 흐름을 멈춘다."""
    if not settings.dify_api_key:
        return _no_key()
    b = await _body(request)
    task_id, sid = str(b.get("task_id") or ""), str(b.get("conversation_id") or "")
    if not SID_RE.match(task_id) or not SID_RE.match(sid):
        return JSONResponse({"detail": "task_id, conversation_id가 필요합니다"}, status_code=400)
    _record(sid, "stopped", task_id=task_id)
    ok, why = await dify.stop(settings.dify_api_base, settings.dify_api_key, task_id)
    if not ok:
        return JSONResponse({"detail": f"중지는 기록해 새 선별·키트는 막았지만 Dify 실행을 멈추지 못했습니다: {why}"}, status_code=502)
    return JSONResponse({"ok": True})


async def message(request: Request):
    if not settings.dify_api_key:
        return _no_key()
    m = await dify.final_message(settings.dify_api_base, settings.dify_api_key, request.path_params["sid"])
    return JSONResponse(m) if m else JSONResponse({"detail": "메시지를 찾을 수 없습니다"}, status_code=404)


async def runs(request: Request) -> JSONResponse:
    return JSONResponse({"runs": data.runs(settings.events_path)})


async def run_detail(request: Request):
    sid = request.path_params["sid"]
    d = data.run_detail(settings.events_path, sid)
    if d is None:
        return JSONResponse({"detail": "기록이 없는 대화입니다"}, status_code=404)
    if request.query_params.get("download"):
        body = json.dumps(d["raw"], ensure_ascii=False, indent=1)
        return Response(body, media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="events_{sid[:8]}.json"'})
    return JSONResponse({k: v for k, v in d.items() if k != "raw"})


async def check(request: Request):
    sid = request.path_params["sid"]
    answer = (await _body(request)).get("answer")
    if not answer:
        if not settings.dify_api_key:
            return _no_key()
        m = await dify.final_message(settings.dify_api_base, settings.dify_api_key, sid)
        if not m:
            return JSONResponse({"detail": "이 대화의 답변을 Dify에서 찾을 수 없습니다 (웹에서 만든 대화만 가져올 수 있음). answer를 직접 보내 주세요"},
                                status_code=404)
        answer = m["answer"]
    return JSONResponse(data.check(answer, settings.events_path, sid, settings.runs_root))


async def results(request: Request) -> JSONResponse:
    return JSONResponse(data.results(settings.runs_root))


async def overview(request: Request) -> JSONResponse:
    return JSONResponse(data.overview(settings.runs_root))


async def docs(request: Request) -> JSONResponse:
    return JSONResponse({"docs": data.docs(settings.kb_dir)})


async def doc(request: Request):
    d = data.doc(settings.kb_dir, request.path_params["name"])
    return JSONResponse(d) if d else JSONResponse({"detail": "문서를 찾을 수 없습니다"}, status_code=404)


KIT_FILES = ("train_curated.ipynb", "train_compare.ipynb", "train_quick.ipynb", "train_confirm.ipynb",
             "train_settings.json", "README.txt", "kit.json")
SID_RE = re.compile(r"^[0-9A-Za-z_-]{1,80}$")
RUN_ID_RE = re.compile(r"^R-[0-9A-Za-z_-]{1,60}$")
MAX_RESULT_BYTES = 20 * 1024 * 1024


async def kit_file(request: Request):
    """학습 키트 파일 내려받기. 정해진 키트 파일과 선별이 만든 데이터 파일(<데이터>_curated.hdf5)만 준다."""
    run_id, name = request.path_params["run_id"], request.path_params["name"]
    if not RUN_ID_RE.match(run_id):
        return JSONResponse({"detail": "잘못된 실행 ID"}, status_code=400)
    run_dir = settings.runs_root / run_id
    if name in KIT_FILES:
        path = run_dir / "kit" / name
    elif re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z_.-]{0,100}_curated\.hdf5", name):
        path = run_dir / name
    else:
        return JSONResponse({"detail": "키트 파일이 아닙니다"}, status_code=400)
    if not path.is_file():
        return JSONResponse({"detail": "파일이 없습니다 (키트를 먼저 만드세요)"}, status_code=404)
    return FileResponse(path, filename=name)


def _record(session_id: str, event: str, **fields) -> None:
    """도구 서버와 같은 형식으로 실행 기록에 한 줄 남긴다."""
    rec = {"ts": dt.datetime.now().isoformat(timespec="milliseconds"), "session_id": session_id, "tool": "web", "event": event, **fields}
    settings.events_path.parent.mkdir(parents=True, exist_ok=True)
    with open(settings.events_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


async def preview(request: Request) -> JSONResponse:
    """확정 전에, 바꾼 가중치로 고르면 기본 가중치와 시범이 몇 개 달라지는지 계산한다. 선별 결과는 저장하지 않는다."""
    b = await _body(request)
    sid, run_id, budget = str(b.get("conversation_id") or ""), str(b.get("run_id") or ""), b.get("budget")
    if not SID_RE.match(sid) or not RUN_ID_RE.match(run_id) or type(budget) is not int:
        return JSONResponse({"detail": "conversation_id, run_id, budget(정수)가 필요합니다"}, status_code=400)
    try:
        weights = select_demos.parse_weights(str(b.get("weights") or ""))
    except ValueError as e:
        return JSONResponse({"detail": str(e)}, status_code=400)
    mine = any(e.get("session_id") == sid and e.get("run_id") == run_id and e.get("tool") == "analyze_data"
               for e in data._events(settings.events_path))
    path = settings.runs_root / run_id / "analysis.json"
    if not mine or not path.is_file():
        return JSONResponse({"detail": "이 대화의 분석 결과가 아닙니다"}, status_code=404)
    analysis = json.loads(path.read_text(encoding="utf-8"))
    n = len(select_demos.candidates(analysis["demos"]))
    if not 10 <= budget <= n:
        return JSONResponse({"detail": f"고를 개수는 10~{n} 사이여야 합니다"}, status_code=400)
    out = await asyncio.to_thread(select_demos.preview, analysis, budget, weights)
    _record(sid, "preview", run_id=run_id, budget=budget, weights=out["weights"], changed=out["changed"])
    return JSONResponse(out)


async def upload_result(request: Request) -> JSONResponse:
    """학습 결과 파일(키트 노트북의 results_main_<지문>.json)을 받아 판정한다. 본문은 파일 내용 그대로 (JSON)."""
    sid = request.path_params["sid"]
    if not SID_RE.match(sid):
        return JSONResponse({"detail": "잘못된 대화 ID"}, status_code=400)
    raw = await request.body()
    if len(raw) > MAX_RESULT_BYTES:
        return JSONResponse({"detail": "결과 파일이 너무 큽니다 (20MB 이하)"}, status_code=413)
    try:
        doc = json.loads(raw.decode("utf-8"))
        res = judge.judge(doc, settings.runs_root)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "JSON 파일이 아닙니다"}, status_code=400)
    except (ValueError, KeyError, TypeError) as e:
        return JSONResponse({"detail": f"판정할 수 없는 결과 파일입니다: {e}"}, status_code=400)
    saved = judge.save(doc, res, settings.runs_root, sid)
    # Dify에서 "학습 결과 보여줘"라고 하면 이 판정을 보여 주도록 도구 서버와 같은 형식으로 기록한다
    _record(sid, "judged", run_id=res["run_id"], kind=res["kind"], judgement_path=str(saved))
    return JSONResponse(res)


DATA_NAME_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z_.-]{0,80}\.hdf5$")
MAX_DATA_BYTES = 2 * 1024 ** 3
HDF5_MAGIC = b"\x89HDF\r\n\x1a\n"


async def upload_data(request: Request) -> JSONResponse:
    """사용자 시범 데이터(robomimic hdf5) 올리기. 본문은 파일 그대로, 이름은 ?name=. 도구 서버의 analyze_data가 이 이름으로 읽는다."""
    import h5py
    name = request.query_params.get("name", "")

    def reject(reason: str, status: int = 400) -> JSONResponse:
        p = intake.not_robomimic(reason)
        return JSONResponse({"detail": f"{p['reason']}. 대안: {p['alternative']}"}, status_code=status)

    if not DATA_NAME_RE.match(name):
        return reject("파일 이름은 영문·숫자·_.- 로 된 .hdf5만 받습니다")
    root = settings.upload_root
    root.mkdir(parents=True, exist_ok=True)
    stem, path, k = name[:-5], root / name, 1
    while path.exists():  # 같은 이름이 있으면 번호를 붙인다 (덮어쓰지 않음)
        path, k = root / f"{stem}_{k}.hdf5", k + 1
    size, head = 0, b""
    try:
        with open(path, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_DATA_BYTES:
                    raise ValueError("파일이 너무 큽니다 (2GB 이하)")
                if len(head) < 8:
                    head += chunk[:8]
                    if len(head) >= 8 and head[:8] != HDF5_MAGIC:
                        raise ValueError("HDF5 파일이 아닙니다")
                f.write(chunk)
        with h5py.File(path, "r") as h:
            if "data" not in h or not len(h["data"]):
                raise ValueError("robomimic 형식이 아닙니다 (data 그룹에 시범이 없음)")
            n = len(h["data"])
    except ValueError as e:
        path.unlink(missing_ok=True)
        return reject(str(e))
    except OSError:
        path.unlink(missing_ok=True)
        return reject("파일을 읽을 수 없습니다 (손상된 HDF5)")
    # 받은 파일은 바로 접수 점검을 해서 선별 요청 전에 알려 준다. 막힌 파일을 요청해도 analyze_data가 다시 막는다
    report = intake.check(path)
    return JSONResponse({"file_name": path.name, "size_mb": round(size / 1e6, 1), "n_demos": n,
                         "support": {k: report[k] for k in ("supported", "problems", "warnings")}})


async def support(request: Request) -> JSONResponse:
    return JSONResponse(intake.support())


async def past_experiments(request: Request) -> JSONResponse:
    """개수 확인 카드에 보여 줄 개수별 학습 결과 (수치는 근거표, 날짜는 gbrain 사본)."""
    dataset = request.query_params.get("dataset", "")
    return JSONResponse(await run_in_threadpool(history.history, dataset))


async def format_list(request: Request) -> JSONResponse:
    return JSONResponse({"sources": await run_in_threadpool(formats.listing, settings.raw_root)})


async def format_detail(request: Request) -> JSONResponse:
    try:
        found = await run_in_threadpool(formats.detail, settings.raw_root, request.path_params["id"])
    except ValueError as e:
        return JSONResponse({"detail": str(e)}, status_code=422)
    if found is None:
        return JSONResponse({"detail": "없는 데이터입니다"}, status_code=404)
    return JSONResponse(found)


async def spa(request: Request):
    """빌드한 화면이 있으면 그 index.html을 돌려준다 (새로고침해도 /demo 같은 주소가 열리게)."""
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "없는 API입니다"}, status_code=404)
    index = settings.web_dist / "index.html"
    if index.exists():
        # 화면을 다시 빌드한 뒤에도 브라우저가 예전 index.html(예전 화면)을 쓰지 않게, 열 때마다 새 판인지 확인하게 한다
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "화면이 빌드되지 않았습니다. web 폴더에서 npm run dev 또는 npm run build"}, status_code=404)


routes = [
    Route("/api/public", public),
    Route("/api/health", health),
    Route("/api/support", support),
    Route("/api/history", past_experiments),
    Route("/api/formats", format_list),
    Route("/api/formats/{id}", format_detail),
    Route("/api/chat", chat, methods=["POST"]),
    Route("/api/approve", approve, methods=["POST"]),
    Route("/api/stop", stop, methods=["POST"]),
    Route("/api/message/{sid}", message),
    Route("/api/runs", runs),
    Route("/api/runs/{sid}", run_detail),
    Route("/api/check/{sid}", check, methods=["POST"]),
    Route("/api/results", results),
    Route("/api/overview", overview),
    Route("/api/docs", docs),
    Route("/api/docs/{name}", doc),
    Route("/api/kit/{run_id}/{name}", kit_file),
    Route("/api/preview", preview, methods=["POST"]),
    Route("/api/results/{sid}", upload_result, methods=["POST"]),
    Route("/api/data", upload_data, methods=["POST"]),
]
app = Starlette(routes=routes, middleware=[Middleware(Guard)])  # 공개 모드(ROBOPICK_PUBLIC=1)일 때만 동작, 규칙은 webapi/guard.py
if (settings.web_dist / "assets").exists():
    app.mount("/assets", StaticFiles(directory=settings.web_dist / "assets"), name="assets")
app.add_route("/{path:path}", spa)
