"""观摩取证接口的路由与响应契约测试。

环境里没有 httpx，这里直接驱动 ASGI 应用，避免为测试新增依赖。
"""
from __future__ import annotations

import asyncio
import json
from copy import deepcopy
from typing import Any

from app.main import app
from app.seed_evidence import EVIDENCE_SEED_ROWS
from app.store import store


def reset_evidence() -> None:
    store.rows("observation")[:] = deepcopy(EVIDENCE_SEED_ROWS["observation"])
    store.rows("feedback")[:] = deepcopy(EVIDENCE_SEED_ROWS["feedback"])
    store.rows("observation_evidence")[:] = deepcopy(EVIDENCE_SEED_ROWS["observation_evidence"])
    store.rows("feedback_todo")[:] = deepcopy(EVIDENCE_SEED_ROWS["feedback_todo"])


def call_app(method: str, path: str, body: Any = None) -> tuple[int, Any]:
    """最小 ASGI 调用器：返回 (状态码, 解析后的 JSON)。"""
    query = ""
    if "?" in path:
        path, query = path.split("?", 1)
    raw_body = json.dumps(body).encode() if body is not None else b""
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": query.encode(),
        "root_path": "",
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(raw_body)).encode()),
        ],
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 8000),
    }
    messages: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        if raw_body and not messages:
            messages.append({"type": "http.request", "body": raw_body, "more_body": False})
            return messages[-1]
        return {"type": "http.disconnect"}

    response_parts: dict[str, Any] = {"body": b"", "status": 0}

    async def send(message: dict[str, Any]) -> None:
        if message["type"] == "http.response.start":
            response_parts["status"] = message["status"]
        elif message["type"] == "http.response.body":
            response_parts["body"] += message.get("body", b"")

    asyncio.run(app(scope, receive, send))
    payload = json.loads(response_parts["body"]) if response_parts["body"] else None
    return int(response_parts["status"]), payload


def test_board_route_not_shadowed_by_resource_route():
    reset_evidence()
    status, payload = call_app("GET", "/api/observation-evidence/board?date=2026-11-26")
    assert status == 200
    assert payload["days"][0]["sessionCount"] == 3
    keys = {row["sessionKey"] for row in payload["days"][0]["sessions"]}
    assert len(keys) == 3, "同名课程不同节次必须是不同场次"


def test_generic_module_route_still_works():
    status, payload = call_app("GET", "/api/observation?size=40")
    assert status == 200
    assert "items" in payload


def test_collect_creates_todo_and_syncs_signer():
    reset_evidence()
    status, payload = call_app(
        "POST", "/api/observation-evidence/sessions/103/collect",
        {"evidenceIds": [17], "observer": "张涛"},
    )
    assert status == 200
    assert payload["todo"]["signer"] == "李芳"
    assert payload["feedback"]["syncedTo"] == "李芳"
    assert payload["syncedEvidence"] == [17]


def test_conflict_guidance_and_makeup_switch():
    reset_evidence()
    status, guide = call_app("POST", "/api/observation-evidence/todos/1/open", {"actor": "陈立"})
    assert status == 200
    assert guide["canContinueWithOriginal"] is False
    assert guide["mustSwitchToMakeup"] is True

    status, blocked = call_app(
        "POST", "/api/observation-evidence/todos/1/choose",
        {"choice": "original", "actor": "陈立"},
    )
    assert status == 400
    assert "转为补课材料" in blocked["detail"]

    status, switched = call_app(
        "POST", "/api/observation-evidence/todos/1/choose",
        {"choice": "makeup", "actor": "陈立"},
    )
    assert status == 200
    assert switched["todo"]["sessionId"] == 102


def test_single_completion_enforced_over_http():
    reset_evidence()
    call_app(
        "POST", "/api/observation-evidence/todos/1/choose",
        {"choice": "makeup", "actor": "陈立"},
    )
    status, _ = call_app("POST", "/api/observation-evidence/todos/1/complete", {"actor": "王敏"})
    assert status == 200
    status, second = call_app("POST", "/api/observation-evidence/todos/1/complete", {"actor": "张涛"})
    assert status == 400
    assert "只允许一位人员" in second["detail"]
