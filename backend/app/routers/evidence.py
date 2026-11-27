"""观摩取证接口：原课/补课取证视图、取证发起、待办冲突与完成。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import evidence

router = APIRouter(prefix="/api/observation-evidence", tags=["观摩取证"])


class CollectPayload(BaseModel):
    evidenceIds: list[int] = Field(default_factory=list)
    observer: str = ""


class ActorPayload(BaseModel):
    actor: str = ""


class ChoosePayload(BaseModel):
    choice: str
    actor: str = ""
    evidenceIds: list[int] | None = None


class MakeupPayload(BaseModel):
    makeupSessionId: int


def _call(func, *args, **kwargs) -> dict[str, Any]:
    try:
        return func(*args, **kwargs)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.get("/board", response_model=dict)
def board(date: str | None = Query(default=None)) -> dict[str, Any]:
    """按日期、节次排列的取证工作表；同一教师同名课程的不同节次各成一场。"""
    return evidence.build_board(date)


@router.get("/todos/{todo_id}", response_model=dict)
def get_todo(todo_id: int) -> dict[str, Any]:
    """查看取证待办详情，含冲突指引。"""
    todo = evidence.find_todo(todo_id)
    if todo is None:
        raise HTTPException(status_code=404, detail=f"取证待办 {todo_id} 不存在")
    return evidence.todo_detail(todo)


@router.post("/sessions/{session_id}/collect", response_model=dict)
def collect(session_id: int, payload: CollectPayload) -> dict[str, Any]:
    """观摩员在场次上发起取证：生成教学反馈待办并同步采用的证据。"""
    return _call(evidence.collect, session_id, payload.evidenceIds, payload.observer)


@router.post("/todos/{todo_id}/open", response_model=dict)
def open_todo(todo_id: int, payload: ActorPayload) -> dict[str, Any]:
    """教师重新打开待办：明确能否按原课继续、是否需要转补课材料。"""
    return _call(evidence.open_todo, todo_id, payload.actor)


@router.post("/todos/{todo_id}/choose", response_model=dict)
def choose(todo_id: int, payload: ChoosePayload) -> dict[str, Any]:
    """处理原课/补课冲突：按原课继续或转到补课材料重新提交。"""
    return _call(evidence.resolve_choice, todo_id, payload.choice, payload.actor, payload.evidenceIds)


@router.post("/todos/{todo_id}/complete", response_model=dict)
def complete(todo_id: int, payload: ActorPayload) -> dict[str, Any]:
    """完成取证：同一待办只允许一位人员完成。"""
    return _call(evidence.complete, todo_id, payload.actor)


@router.post("/makeup/{makeup_session_id}/mark-conflict", response_model=dict)
def mark_conflict(makeup_session_id: int) -> dict[str, Any]:
    """补课登记后标记原课取证冲突：只影响被补原课的待办。"""
    return _call(evidence.attach_makeup, makeup_session_id)
