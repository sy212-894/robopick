"""공개 모드 검사 (10단계 C7). 환경 변수 ROBOPICK_PUBLIC=1일 때만 켜진다. 꺼져 있으면 아무것도 바꾸지 않는다.

ROBOPICK_PUBLIC        1이면 공개 모드
ROBOPICK_ACCESS_CODE   접속 코드. 공개 모드인데 비어 있으면 /api 전체를 막는다 (코드 없이 열리는 일이 없게)
ROBOPICK_RATE_PER_MIN  접속 주소(IP)당 분당 채팅·승인 횟수 (기본 10)
ROBOPICK_DAILY_MAX     하루 전체 채팅 횟수 (기본 100)

규칙은 specs/10_deploy/requirements.md. 순수 ASGI 방식이라 SSE(실시간 흐름) 응답을 버퍼링하지 않는다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from collections import defaultdict, deque
from http.cookies import SimpleCookie

COOKIE = "rp_access"
HEADER = b"x-access-code"
_SECRET = secrets.token_bytes(32)  # 서버를 다시 켜면 이미 받은 쿠키는 무효가 된다

# 공개 모드에서 끄는 경로: (메서드 또는 None=전부, 경로 정규식)
DISABLED = [
    (None, re.compile(r"^/api/data$")),            # 시범 데이터 올리기
    ("POST", re.compile(r"^/api/results/[^/]+$")),  # 학습 결과 올리기
    (None, re.compile(r"^/api/runs$")),            # 다른 사람 대화까지 보이는 실행 기록 목록
]
OPEN = {"/api/public", "/api/login"}  # 코드 없이 볼 수 있는 경로
LIMITED = {"/api/chat", "/api/approve"}  # 횟수 제한을 받는 경로
LOGIN_PER_MIN = 5


def enabled() -> bool:
    return os.environ.get("ROBOPICK_PUBLIC", "") == "1"


def _code() -> str:
    return os.environ.get("ROBOPICK_ACCESS_CODE", "")


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def token(code: str) -> str:
    return hmac.new(_SECRET, code.encode("utf-8"), hashlib.sha256).hexdigest()


def code_ok(candidate: str) -> bool:
    code = _code()
    return bool(code) and hmac.compare_digest(candidate.encode("utf-8"), code.encode("utf-8"))


class Limiter:
    """분당(접속 주소별)과 하루(전체) 횟수. 메모리에만 두므로 서버를 다시 켜면 비워진다."""

    def __init__(self) -> None:
        self.hits: dict[str, deque[float]] = defaultdict(deque)
        self.day = ""
        self.day_count = 0

    def per_minute(self, key: str, limit: int, now: float) -> bool:
        q = self.hits[key]
        while q and now - q[0] >= 60:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True

    def per_day(self, limit: int, today: str) -> bool:
        if today != self.day:
            self.day, self.day_count = today, 0
        if self.day_count >= limit:
            return False
        self.day_count += 1
        return True


limiter = Limiter()


def reset() -> None:
    """시험용: 횟수 기록을 비운다."""
    global limiter
    limiter = Limiter()


def _json(status: int, detail: str, extra: list[tuple[bytes, bytes]] | None = None) -> tuple[int, list, bytes]:
    body = json.dumps({"detail": detail}, ensure_ascii=False).encode("utf-8")
    headers = [(b"content-type", b"application/json; charset=utf-8"), (b"content-length", str(len(body)).encode())]
    return status, headers + (extra or []), body


def _client_ip(scope, headers: dict[bytes, bytes]) -> str:
    # 터널(cloudflared)이 붙인 값. 공개 모드에서 밖의 요청은 모두 터널을 거친다
    return (headers.get(b"cf-connecting-ip") or b"").decode() or (scope.get("client") or ("?",))[0]


class Guard:
    def __init__(self, app, now=time.time) -> None:
        self.app = app
        self.now = now

    async def _reply(self, send, status: int, headers: list, body: bytes) -> None:
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not enabled():
            return await self.app(scope, receive, send)
        path, method = scope["path"], scope["method"]
        if not path.startswith("/api/"):
            return await self.app(scope, receive, send)  # 화면 파일은 코드 입력 화면을 보여야 하므로 연다
        headers = {k: v for k, v in scope["headers"]}
        ip = _client_ip(scope, headers)
        now = self.now()

        if path == "/api/public":
            return await self._reply(send, *self._public(headers))
        if not _code():
            return await self._reply(send, *_json(503, "공개 모드인데 접속 코드가 설정되지 않았습니다 (ROBOPICK_ACCESS_CODE)"))
        if path == "/api/login":
            return await self._login(scope, receive, send, ip, now)
        if not self._authed(headers):
            return await self._reply(send, *_json(401, "접속 코드가 필요합니다"))
        for m, rx in DISABLED:
            if (m is None or m == method) and rx.match(path):
                return await self._reply(send, *_json(403, "공개 시범에서는 꺼져 있는 기능입니다"))
        if path in LIMITED and method == "POST":
            if not limiter.per_minute(f"min:{ip}", _int("ROBOPICK_RATE_PER_MIN", 10), now):
                return await self._reply(send, *_json(429, "요청이 너무 잦습니다. 잠시 뒤에 다시 해 주세요", [(b"retry-after", b"60")]))
            today = dt.datetime.fromtimestamp(now).strftime("%Y-%m-%d")
            if path == "/api/chat" and not limiter.per_day(_int("ROBOPICK_DAILY_MAX", 100), today):
                return await self._reply(send, *_json(429, "오늘의 시범 사용 한도에 닿았습니다. 내일 다시 해 주세요"))
        return await self.app(scope, receive, send)

    def _authed(self, headers: dict[bytes, bytes]) -> bool:
        if code_ok((headers.get(HEADER) or b"").decode("utf-8", "replace")):
            return True
        jar = SimpleCookie((headers.get(b"cookie") or b"").decode("utf-8", "replace"))
        got = jar.get(COOKIE)
        return bool(got) and hmac.compare_digest(got.value, token(_code()))

    def _public(self, headers: dict[bytes, bytes]) -> tuple[int, list, bytes]:
        body = json.dumps({"public": True, "authed": bool(_code()) and self._authed(headers),
                           "notice": "AI가 만든 답입니다. 근거표에 없는 것은 확인되지 않았습니다. 대화 내용은 기록됩니다."},
                          ensure_ascii=False).encode("utf-8")
        return 200, [(b"content-type", b"application/json; charset=utf-8"), (b"content-length", str(len(body)).encode())], body

    async def _login(self, scope, receive, send, ip: str, now: float) -> None:
        if scope["method"] != "POST":
            return await self._reply(send, *_json(405, "POST만 받습니다"))
        if not limiter.per_minute(f"login:{ip}", LOGIN_PER_MIN, now):
            return await self._reply(send, *_json(429, "시도가 너무 잦습니다. 잠시 뒤에 다시 해 주세요", [(b"retry-after", b"60")]))
        raw = b""
        while True:
            msg = await receive()
            raw += msg.get("body", b"")
            if not msg.get("more_body"):
                break
            if len(raw) > 4096:
                return await self._reply(send, *_json(413, "본문이 너무 큽니다"))
        try:
            given = str(json.loads(raw.decode("utf-8")).get("code", ""))
        except (ValueError, AttributeError, UnicodeDecodeError):
            given = ""
        if not code_ok(given):
            return await self._reply(send, *_json(401, "접속 코드가 맞지 않습니다"))
        cookie = f"{COOKIE}={token(_code())}; Path=/; HttpOnly; SameSite=Lax; Max-Age=43200".encode()
        await self._reply(send, *_json(200, "ok", [(b"set-cookie", cookie)]))
