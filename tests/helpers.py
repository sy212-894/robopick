"""테스트에서 사람의 개수 확정을 흉내 낸다 (Dify의 '개수 확정 기록' 노드가 하는 log_event 호출과 같다)."""
import json


async def confirm(session, sid: str, budget: int, run_id: str | None = None, event: str = "approved", weights: str | None = None):
    if run_id is None:
        res = await session.call_tool("pending_analysis", {"session_id": sid})
        run_id = json.loads(res.content[0].text)["run_id"]
    detail = f"개수 확정 {budget}개" if event == "approved" else "개수 확인 취소"
    if weights is not None:
        detail += f" 가중치 [{weights}]"
    res = await session.call_tool("log_event", {"stage": "approval", "event": event, "detail": detail, "run_id": run_id, "session_id": sid})
    assert not res.isError, res.content
