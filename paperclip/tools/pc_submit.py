"""직원용 제출 도우미 (8-4). 현재 티켓에 댓글을 달거나 제출/반려한다. 키는 실행 환경에서만 읽는다.

  python3 out/pc_submit.py comment out/c.md   현재 티켓에 댓글
  python3 out/pc_submit.py done out/c.md      댓글과 함께 제출(통과). 실행 정책이 있으면 시스템이 다음 단계로 넘긴다
  python3 out/pc_submit.py revise out/c.md    댓글과 함께 반려(변경 요청)
댓글 파일은 UTF-8 텍스트. 한 줄로 끝나고, 성공하면 OK를 찍는다.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

verb, path = sys.argv[1], sys.argv[2]
token, run_id = os.environ.get("PAPERCLIP_API_KEY"), os.environ.get("PAPERCLIP_RUN_ID")
task = os.environ.get("PAPERCLIP_TASK_ID") or os.environ.get("PAPERCLIP_ISSUE_ID")
if not (token and run_id and task):
    raise SystemExit("Paperclip 실행 환경이 아니다 (PAPERCLIP_API_KEY, PAPERCLIP_RUN_ID, PAPERCLIP_TASK_ID 필요)")
try:
    text = Path(path).read_text(encoding="utf-8-sig").strip()
except UnicodeDecodeError:
    print("제출 거부: 파일이 UTF-8이 아니다(글자가 깨졌다). write_file 도구로 파일을 다시 만들어 제출한다.")
    sys.exit(2)
import re as _re
_bad = _re.findall(r"[一-鿿぀-ヿ]+|�+", text)  # 한자·일본어 조각 (한국어로만 쓴다는 규칙을 코드로 강제)
if _bad:
    print("제출 거부: 한국어가 아닌 글자(깨진 글자 포함)가 섞여 있다 -> " + ", ".join(_bad).replace("�", "?") + " . 그 부분만 한국어로 고쳐 다시 제출한다.")
    sys.exit(2)
base = os.environ.get("PAPERCLIP_API_URL", "http://127.0.0.1:3100").rstrip("/")
base = base if base.endswith("/api") else base + "/api"
if verb == "comment":
    method, url, body = "POST", f"{base}/issues/{task}/comments", {"body": text}
elif verb == "done":
    method, url, body = "PATCH", f"{base}/issues/{task}", {"status": "done", "comment": text}
elif verb == "revise":
    method, url, body = "PATCH", f"{base}/issues/{task}", {"status": "in_progress", "comment": "Changes requested: " + text}
else:
    raise SystemExit("verb는 comment, done, revise 중 하나")
req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), method=method, headers={
    "Content-Type": "application/json; charset=utf-8", "Authorization": "Bearer " + token, "X-Paperclip-Run-Id": run_id})
try:
    with urllib.request.urlopen(req, timeout=30):
        print("OK", verb, task)
except urllib.error.HTTPError as e:
    raise SystemExit(f"HTTP {e.code}: " + e.read().decode("utf-8", errors="replace")[:300])
