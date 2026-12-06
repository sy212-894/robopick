"""Agent-side UTF-8 transport. Reads run credentials from injected environment only."""
import json
import os
import sys
import urllib.request
import urllib.error
from pathlib import Path

method, resource = sys.argv[1:3]
token = os.environ.get('PAPERCLIP_API_KEY')
run_id = os.environ.get('PAPERCLIP_RUN_ID')
task_id = os.environ.get('PAPERCLIP_TASK_ID') or os.environ.get('PAPERCLIP_ISSUE_ID')
if not token or not run_id:
    raise SystemExit('This helper requires a Paperclip agent run; credentials must not be passed as arguments.')
if not resource.startswith('/issues/') or '..' in resource:
    raise SystemExit('Only issue APIs are supported.')
if method != 'GET' and (not task_id or not (resource == '/issues/' + task_id or resource.startswith('/issues/' + task_id + '/'))):
    raise SystemExit('Writes are restricted to the current assigned task.')
base = os.environ.get('PAPERCLIP_API_URL', 'http://127.0.0.1:3100').rstrip('/')
if not base.endswith('/api'):
    base += '/api'
payload = None
if len(sys.argv) > 3:
    value = json.loads(Path(sys.argv[3]).read_text(encoding='utf-8-sig'))
    payload = json.dumps(value, ensure_ascii=False).encode('utf-8')
request = urllib.request.Request(base + resource, data=payload, method=method, headers={
    'Content-Type': 'application/json; charset=utf-8',
    'Authorization': 'Bearer ' + token,
    'X-Paperclip-Run-Id': run_id,
})
try:
    with urllib.request.urlopen(request, timeout=30) as response:
        value = json.load(response)
    # Output is ASCII-safe even when the Windows console has a legacy code page.
    print(json.dumps(value, ensure_ascii=True))
except urllib.error.HTTPError as error:
    raise SystemExit(f'HTTP {error.code}: ' + error.read().decode('utf-8', errors='replace'))
