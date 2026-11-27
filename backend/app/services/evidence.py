"""课堂观摩取证领域服务：原课/补课场次视图、取证发起、教学反馈待办与冲突处理。

核心约束：
1. 场次按“教师 + 课程 + 日期 + 节次”识别，同名课程的不同节次不会被合并。
2. 取证从场次上发起，后端生成教学反馈待办，并把采用的证据同步给签收教师。
3. 补课与已采用的原课证据冲突时，教师重新打开待办必须得到明确指引：
   能否按原课继续，还是必须转到补课材料。
4. 同一取证待办只允许一位人员完成取证。
5. 已签收的反馈冻结当时的场次与证据快照，不受后续改课影响。
"""
from __future__ import annotations

from typing import Any

from app.store import store

EVIDENCE_MODULE = "observation_evidence"
TODO_MODULE = "feedback_todo"
SESSION_MODULE = "observation"

ADOPTABLE_STATUSES = ("可采用", "已采用")

TODO_STATUS_PENDING = "待取证"
TODO_STATUS_CONFLICT = "冲突待选择"
TODO_STATUS_DONE = "已完成"

CHOICE_LABELS = {
    "original": "按原课取证继续填写",
    "makeup": "转到补课材料再提交",
}


def _text(value: Any) -> str:
    return str(value or "").strip()


def session_key(session: dict[str, Any]) -> str:
    """场次唯一键：同名课程必须靠日期和节次区分，不能只看名称。"""
    return "|".join(
        _text(session.get(field))
        for field in ("教师姓名", "课程名称", "授课日期", "观摩节次")
    )


def find_session(session_id: int) -> dict[str, Any] | None:
    return store.find(SESSION_MODULE, session_id)


def session_evidence(session_id: int) -> list[dict[str, Any]]:
    return [row for row in store.rows(EVIDENCE_MODULE) if int(row.get("sessionId", 0)) == session_id]


def find_todo(todo_id: int) -> dict[str, Any] | None:
    return store.find(TODO_MODULE, todo_id)


def find_feedback(feedback_id: int) -> dict[str, Any] | None:
    return store.find("feedback", feedback_id)


def _session_brief(session: dict[str, Any] | None) -> dict[str, Any] | None:
    if session is None:
        return None
    return {
        "id": int(session["id"]),
        "教师姓名": session.get("教师姓名", ""),
        "课程名称": session.get("课程名称", ""),
        "授课日期": session.get("授课日期", ""),
        "观摩节次": session.get("观摩节次", ""),
        "sessionType": session.get("sessionType", "原课"),
        "sessionKey": session_key(session),
    }


def _period_order(session: dict[str, Any]) -> int:
    try:
        return int(session.get("periodOrder", 0))
    except (TypeError, ValueError):
        return 0


def _evidence_item(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(row.get("id", 0)),
        "sessionId": int(row.get("sessionId", 0)),
        "type": row.get("type", ""),
        "title": row.get("title", ""),
        "summary": row.get("summary", ""),
        "collector": row.get("collector", ""),
        "recordedAt": row.get("recordedAt", ""),
        "status": row.get("status", ""),
        "adoptable": row.get("status") in ADOPTABLE_STATUSES,
        "adoptedTodoId": row.get("adoptedTodoId"),
        "adoptedBy": row.get("adoptedBy", ""),
        "adoptedAt": row.get("adoptedAt", ""),
        "conflictNote": row.get("conflictNote", ""),
    }


def _todo_brief(todo: dict[str, Any] | None) -> dict[str, Any] | None:
    if todo is None:
        return None
    feedback = find_feedback(int(todo.get("feedbackId", 0)))
    session = find_session(int(todo.get("sessionId", 0)))
    return {
        "id": int(todo["id"]),
        "feedbackId": int(todo.get("feedbackId", 0)),
        "sessionId": int(todo.get("sessionId", 0)),
        "sessionKey": todo.get("sessionKey", ""),
        "session": _session_brief(session),
        "evidenceIds": list(todo.get("evidenceIds", [])),
        "observer": todo.get("observer", ""),
        "signer": todo.get("signer", ""),
        "status": todo.get("status", ""),
        "completedBy": todo.get("completedBy", ""),
        "completedAt": todo.get("completedAt", ""),
        "openedCount": todo.get("openedCount", 0),
        "lastOpenedBy": todo.get("lastOpenedBy", ""),
        "lastOpenedAt": todo.get("lastOpenedAt", ""),
        "syncedTo": todo.get("syncedTo", ""),
        "feedbackStatus": feedback.get("status", "") if feedback else "",
        "feedbackSignedSessionId": feedback.get("signedSessionId") if feedback else None,
        "hasConflict": bool(todo.get("conflict")),
        "conflict": _conflict_view(todo),
        "signedSnapshot": todo.get("signedSnapshot"),
    }


def todo_detail(todo: dict[str, Any]) -> dict[str, Any]:
    view = _todo_brief(todo) or {}
    view["evidence"] = [
        _evidence_item(row) for row in store.rows(EVIDENCE_MODULE)
        if int(row.get("id", 0)) in list(todo.get("evidenceIds", []))
    ]
    view["guide"] = _conflict_view(todo)
    return view


def _conflict_view(todo: dict[str, Any]) -> dict[str, Any] | None:
    conflict = todo.get("conflict")
    if not conflict:
        return None
    makeup = find_session(int(conflict.get("makeupSessionId", 0)))
    can_original = bool(conflict.get("canContinueWithOriginal"))
    options = [
        {
            "choice": "original",
            "label": CHOICE_LABELS["original"],
            "allowed": can_original,
            "reason": "" if can_original else _text(conflict.get("summary")),
        },
        {
            "choice": "makeup",
            "label": CHOICE_LABELS["makeup"],
            "allowed": True,
            "reason": "" if can_original else "补课材料已具备可采用证据，可转到补课后重新提交",
        },
    ]
    return {
        "hard": bool(conflict.get("hard")),
        "canContinueWithOriginal": can_original,
        "requiredAction": conflict.get("requiredAction", ""),
        "summary": conflict.get("summary", ""),
        "reasons": list(conflict.get("reasons", [])),
        "makeupSession": _session_brief(makeup),
        "resolvedChoice": conflict.get("resolvedChoice", ""),
        "resolvedBy": conflict.get("resolvedBy", ""),
        "resolvedAt": conflict.get("resolvedAt", ""),
        "options": options,
    }


def _session_view(session: dict[str, Any]) -> dict[str, Any]:
    evidence = session_evidence(int(session["id"]))
    adopted_ids = [
        int(row["id"]) for row in evidence
        if row.get("status") == "已采用" and row.get("adoptedTodoId") is not None
    ]
    original = find_session(int(session["makeupOf"])) if session.get("makeupOf") else None
    todos = [
        row for row in store.rows(TODO_MODULE)
        if int(row.get("sessionId", 0)) == int(session["id"])
        or int(row.get("sourceSessionId", 0)) == int(session["id"])
    ]
    active = next(
        (row for row in todos if row.get("status") != TODO_STATUS_DONE),
        None,
    )
    feedback_ids = sorted({int(row.get("feedbackId", 0)) for row in todos if row.get("feedbackId")})
    return {
        "id": int(session["id"]),
        "sessionKey": session_key(session),
        "教师姓名": session.get("教师姓名", ""),
        "课程名称": session.get("课程名称", ""),
        "授课日期": session.get("授课日期", ""),
        "观摩节次": session.get("观摩节次", ""),
        "periodOrder": _period_order(session),
        "教室编号": session.get("教室编号", ""),
        "观摩人员": session.get("观摩人员", ""),
        "评分等级": session.get("评分等级", ""),
        "亮点摘要": session.get("亮点摘要", ""),
        "status": session.get("status", ""),
        "sessionType": session.get("sessionType", "原课"),
        "makeupOf": int(session["makeupOf"]) if session.get("makeupOf") else None,
        "originalSession": _session_brief(original),
        "makeupReason": session.get("makeupReason", ""),
        "evidence": [_evidence_item(row) for row in evidence],
        "adoptableEvidence": [
            _evidence_item(row) for row in evidence if row.get("status") in ADOPTABLE_STATUSES
        ],
        "adoptedEvidenceIds": adopted_ids,
        "feedbackIds": feedback_ids,
        "activeTodo": _todo_brief(active),
        "todos": [_todo_brief(row) for row in todos],
    }


def build_board(date: str | None = None) -> dict[str, Any]:
    """按日期、节次排列当天记录；同教师同课程的不同节次各成一场。"""
    sessions = store.rows(SESSION_MODULE)
    filtered = [
        row for row in sessions
        if date is None or _text(row.get("授课日期")) == date
    ]
    by_date: dict[str, list[dict[str, Any]]] = {}
    for session in filtered:
        by_date.setdefault(_text(session.get("授课日期")), []).append(session)

    days = []
    for day in sorted(by_date):
        ordered = sorted(by_date[day], key=lambda row: (_period_order(row), int(row.get("id", 0))))
        sessions_view = [_session_view(row) for row in ordered]
        days.append({
            "date": day,
            "sessionCount": len(sessions_view),
            "sessions": sessions_view,
        })

    total_sessions = len(filtered)
    total_evidence = sum(len(session_evidence(int(row["id"]))) for row in filtered)
    adoptable = sum(
        1 for row in store.rows(EVIDENCE_MODULE)
        if int(row.get("sessionId", 0)) in {int(item["id"]) for item in filtered}
        and row.get("status") in ADOPTABLE_STATUSES
    )
    open_todos = [
        row for row in store.rows(TODO_MODULE)
        if row.get("status") != TODO_STATUS_DONE
    ]
    return {
        "date": date,
        "days": days,
        "summary": {
            "sessionCount": total_sessions,
            "evidenceCount": total_evidence,
            "adoptableCount": adoptable,
            "openTodoCount": len(open_todos),
            "conflictTodoCount": sum(1 for row in open_todos if row.get("conflict")),
        },
        "todos": [_todo_brief(row) for row in store.rows(TODO_MODULE)],
    }


def _next_id(module: str) -> int:
    return max((int(row.get("id", 0)) for row in store.rows(module)), default=0) + 1


def collect(session_id: int, evidence_ids: list[int], observer: str) -> dict[str, Any]:
    """观摩员在场次上发起取证：生成教学反馈待办并同步采用的证据。"""
    session = find_session(session_id)
    if session is None:
        raise ValueError(f"观摩场次 #{session_id} 不存在")
    observer = _text(observer)
    if not observer:
        raise ValueError("发起取证必须填写观摩员")

    ids = [int(item) for item in evidence_ids]
    if not ids:
        raise ValueError("请至少选择一条可采用证据")
    evidence = [row for row in session_evidence(session_id) if int(row.get("id", 0)) in ids]
    if len(evidence) != len(set(ids)):
        raise ValueError("所选证据不属于该观摩场次")
    for row in evidence:
        if row.get("status") not in ADOPTABLE_STATUSES:
            raise ValueError(f"证据 #{row.get('id')} 当前状态为'{row.get('status')}'，不可采用")
        if row.get("adoptedTodoId") is not None and int(row["adoptedTodoId"]) != 0:
            raise ValueError(f"证据 #{row.get('id')} 已被取证待办 #{row['adoptedTodoId']} 采用，不能重复取证")

    active = next(
        (row for row in store.rows(TODO_MODULE)
         if int(row.get("sourceSessionId", 0)) == session_id
         and row.get("status") != TODO_STATUS_DONE),
        None,
    )
    if active is not None:
        raise ValueError(f"该场次已有未完成的取证待办 #{active['id']}，请先完成或处理冲突")

    feedback_rows = store.rows("feedback")
    feedback_id = _next_id("feedback")
    evidence_labels = "、".join(f"#{row['id']}" for row in evidence)
    feedback = {
        "id": feedback_id,
        "status": "待签收",
        "pending": True,
        "abnormal": False,
        "反馈对象": session.get("教师姓名", ""),
        "反馈要点": f"课堂观摩取证：{session.get('亮点摘要', '') or session.get('课程名称', '')}",
        "改进建议": f"依据采用的观摩证据（{evidence_labels}）跟进课堂改进",
        "反馈来源": f"observation:{session_id}",
        "接收教师": session.get("教师姓名", ""),
        "反馈日期": session.get("授课日期", ""),
        "处理期限": "",
        "备注说明": (
            f"采用场次：{session.get('sessionType', '原课')} {session.get('授课日期', '')} "
            f"{session.get('观摩节次', '')}；采用证据：{evidence_labels}"
        ),
        "adoptedSessionId": session_id,
        "sessionKey": session_key(session),
        "adoptedEvidence": ids,
        "syncedEvidence": ids,
        "syncedTo": session.get("教师姓名", ""),
        "signedSessionId": None,
        "signedSessionKey": "",
        "signedEvidence": [],
        "signedAt": "",
        "todoId": None,
    }
    feedback_rows.append(feedback)

    todo_id = _next_id(TODO_MODULE)
    feedback["todoId"] = todo_id
    todo = {
        "id": todo_id,
        "feedbackId": feedback_id,
        "sessionId": session_id,
        "sourceSessionId": session_id,
        "sessionKey": session_key(session),
        "evidenceIds": ids,
        "observer": observer,
        "signer": session.get("教师姓名", ""),
        "status": TODO_STATUS_PENDING,
        "completedBy": "",
        "completedAt": "",
        "createdAt": f"取自 {session.get('授课日期', '')} {session.get('观摩节次', '')}",
        "openedCount": 0,
        "lastOpenedBy": "",
        "lastOpenedAt": "",
        "relatedMakeupSessionId": None,
        "conflict": None,
        "signedSnapshot": None,
        "syncedTo": session.get("教师姓名", ""),
    }
    store.rows(TODO_MODULE).append(todo)

    now = todo["createdAt"]
    for row in evidence:
        row["status"] = "已采用"
        row["adoptedTodoId"] = todo_id
        row["adoptedBy"] = observer
        row["adoptedAt"] = now

    return {
        "message": (
            f"已为观摩场次 #{session_id}（{session.get('授课日期', '')} "
            f"{session.get('观摩节次', '')}）生成取证待办 #{todo_id}，"
            f"采用的证据 {'、'.join(f'#{item}' for item in ids)} 已同步给签收人 {todo['signer']}"
        ),
        "todo": _todo_brief(todo),
        "feedback": feedback,
        "syncedEvidence": ids,
        "syncedTo": todo["signer"],
    }


def _mark_evidence(evidence_ids: list[int], todo_id: int, actor: str) -> None:
    for row in store.rows(EVIDENCE_MODULE):
        if int(row.get("id", 0)) not in evidence_ids:
            continue
        row["status"] = "已采用"
        row["adoptedTodoId"] = todo_id
        row["adoptedBy"] = actor
        row["adoptedAt"] = "重新取证"


def _sync_to_signer(todo: dict[str, Any], session: dict[str, Any], evidence_ids: list[int]) -> bool:
    """把实际采用的观摩证据同步给签收人（反馈单与待办同步更新）。

    已签收/已办结的反馈保留签收时的场次快照，后续补课不改写它的指向。
    """
    feedback = find_feedback(int(todo.get("feedbackId", 0)))
    if feedback is not None and feedback.get("status") in ("已签收", "已办结"):
        feedback.setdefault("syncHistory", []).append({
            "sessionId": int(session["id"]),
            "evidenceIds": evidence_ids,
            "note": "反馈已签收，仍指向签收时采用的场次，本次同步仅登记不改写",
        })
        todo["syncedTo"] = todo.get("signer", "")
        return False
    if feedback is not None:
        feedback["adoptedSessionId"] = int(session["id"])
        feedback["sessionKey"] = session_key(session)
        feedback["adoptedEvidence"] = evidence_ids
        feedback["syncedEvidence"] = evidence_ids
        feedback["syncedTo"] = todo.get("signer", "")
        feedback["反馈来源"] = f"observation:{int(session['id'])}"
        labels = "、".join(f"#{item}" for item in evidence_ids)
        feedback["备注说明"] = (
            f"采用场次：{session.get('sessionType', '原课')} {session.get('授课日期', '')} "
            f"{session.get('观摩节次', '')}；采用证据：{labels}"
        )
    todo["syncedTo"] = todo.get("signer", "")
    return True


def open_todo(todo_id: int, actor: str) -> dict[str, Any]:
    """教师重新打开待办：返回能否按原课继续、是否必须转补课材料的明确指引。"""
    todo = find_todo(todo_id)
    if todo is None:
        raise ValueError(f"取证待办 #{todo_id} 不存在")
    actor = _text(actor)
    if not actor:
        raise ValueError("打开待办必须填写打开人")
    if todo.get("status") == TODO_STATUS_DONE:
        raise ValueError(f"取证待办 #{todo_id} 已完成，无需再次打开")

    todo["openedCount"] = int(todo.get("openedCount", 0)) + 1
    todo["lastOpenedBy"] = actor
    todo["lastOpenedAt"] = "重新打开"
    conflict = _conflict_view(todo)
    if conflict and conflict["hard"] and not conflict["canContinueWithOriginal"]:
        message = (
            f"取证待办 #{todo_id} 与原课采用证据冲突：{conflict['summary']}。"
            "手上的意见不能按原课取证继续填写，需转到补课材料再提交"
        )
    elif conflict:
        message = f"取证待办 #{todo_id} 存在补课冲突，但可按原课取证继续填写"
    else:
        message = f"取证待办 #{todo_id} 已打开，可按原课取证继续填写"
    return {
        "todo": _todo_brief(todo),
        "message": message,
        "canContinueWithOriginal": bool(conflict and conflict["canContinueWithOriginal"])
        if conflict else True,
        "mustSwitchToMakeup": bool(conflict and conflict["hard"] and not conflict["canContinueWithOriginal"]),
        "conflict": conflict,
    }


def resolve_choice(
    todo_id: int,
    choice: str,
    actor: str,
    evidence_ids: list[int] | None = None,
) -> dict[str, Any]:
    """处理原课/补课冲突：按原课继续或转到补课材料重新提交。"""
    todo = find_todo(todo_id)
    if todo is None:
        raise ValueError(f"取证待办 #{todo_id} 不存在")
    if todo.get("status") == TODO_STATUS_DONE:
        raise ValueError(f"取证待办 #{todo_id} 已完成，不能再切换取证材料")
    choice = _text(choice)
    if choice not in CHOICE_LABELS:
        raise ValueError("取证选择只能是 original（按原课继续）或 makeup（转到补课材料）")
    actor = _text(actor)
    if not actor:
        raise ValueError("处理取证冲突必须填写处理人")

    conflict = todo.get("conflict")
    if choice == "original" and conflict:
        if not conflict.get("canContinueWithOriginal"):
            raise ValueError(
                f"取证待办 #{todo_id} 不能按原课取证继续填写："
                f"{conflict.get('summary', '原课采用证据与补课记录冲突')}。"
                "请转为补课材料后再提交"
            )
        todo["conflict"]["resolvedChoice"] = "original"
        todo["conflict"]["resolvedBy"] = actor
        todo["conflict"]["resolvedAt"] = "按原课继续"
        if todo.get("status") == TODO_STATUS_CONFLICT:
            todo["status"] = TODO_STATUS_PENDING
        return {
            "todo": _todo_brief(todo),
            "message": f"取证待办 #{todo_id} 已按原课取证继续，采用证据保持不变",
        }

    if choice == "makeup":
        makeup_id = int((conflict or {}).get("makeupSessionId", 0))
        makeup = find_session(makeup_id)
        if makeup is None:
            raise ValueError(f"补课场次 #{makeup_id or '—'} 不存在，无法转取补课材料")

        makeup_evidence = [
            row for row in session_evidence(makeup_id)
            if row.get("status") in ADOPTABLE_STATUSES
            and (row.get("adoptedTodoId") in (None, 0, todo_id))
        ]
        selected = (
            [int(item) for item in evidence_ids]
            if evidence_ids
            else [int(row["id"]) for row in makeup_evidence]
        )
        if not selected:
            raise ValueError("补课场次暂无可采用的证据，无法转到补课材料")
        selected_rows = [
            row for row in session_evidence(makeup_id)
            if int(row.get("id", 0)) in selected
        ]
        if len(selected_rows) != len(set(selected)):
            raise ValueError("所选补课证据不属于该补课场次")

        todo["sessionId"] = makeup_id
        todo["sessionKey"] = session_key(makeup)
        todo["evidenceIds"] = selected
        todo["relatedMakeupSessionId"] = makeup_id
        if todo.get("conflict") is not None:
            todo["conflict"]["resolvedChoice"] = "makeup"
            todo["conflict"]["resolvedBy"] = actor
            todo["conflict"]["resolvedAt"] = "转到补课材料"
        _mark_evidence(selected, todo_id, actor)
        synced = _sync_to_signer(todo, makeup, selected)
        return {
            "todo": _todo_brief(todo),
            "message": (
                f"取证待办 #{todo_id} 已转到补课场次 #{makeup_id}"
                f"（{makeup.get('授课日期', '')} {makeup.get('观摩节次', '')}），"
                "采用补课证据后重新提交"
            ),
            "syncedEvidence": selected,
            "syncedTo": todo.get("signer", ""),
            "feedbackUpdated": synced,
        }

    raise ValueError("未知取证选择")


def complete(todo_id: int, actor: str) -> dict[str, Any]:
    """完成取证：同一待办只允许一位人员完成。"""
    todo = find_todo(todo_id)
    if todo is None:
        raise ValueError(f"取证待办 #{todo_id} 不存在")
    actor = _text(actor)
    if not actor:
        raise ValueError("完成取证必须填写取证人员")
    if todo.get("status") == TODO_STATUS_DONE:
        done_by = _text(todo.get("completedBy"))
        if done_by and done_by == actor:
            raise ValueError(f"取证待办 #{todo_id} 已由 {done_by} 完成，无需重复取证")
        raise ValueError(
            f"同一取证待办只允许一位人员完成取证，该待办已由 {done_by or '另一位人员'} 完成"
        )
    if not todo.get("evidenceIds"):
        raise ValueError(f"取证待办 #{todo_id} 尚未采用任何证据，无法完成取证")
    if todo.get("conflict") and todo.get("conflict", {}).get("hard"):
        if not todo["conflict"].get("resolvedChoice"):
            raise ValueError(
                f"取证待办 #{todo_id} 存在补课冲突且尚未选择取证材料，请先重新打开待办并按提示处理"
            )

    todo["status"] = TODO_STATUS_DONE
    todo["completedBy"] = actor
    todo["completedAt"] = "完成取证"
    todo["signedSnapshot"] = {
        "feedbackId": int(todo.get("feedbackId", 0)),
        "sessionId": int(todo.get("sessionId", 0)),
        "sessionKey": todo.get("sessionKey", ""),
        "evidenceIds": list(todo.get("evidenceIds", [])),
        "signedAt": "完成取证",
    }
    for row in store.rows(EVIDENCE_MODULE):
        if int(row.get("id", 0)) in list(todo.get("evidenceIds", [])):
            row["adoptedBy"] = actor
    return {
        "todo": _todo_brief(todo),
        "message": f"取证待办 #{todo_id} 已由 {actor} 完成取证，采用的观摩证据已同步给签收人 {todo.get('signer', '')}",
        "syncedEvidence": list(todo.get("evidenceIds", [])),
        "syncedTo": todo.get("signer", ""),
    }


def attach_makeup(makeup_session_id: int) -> dict[str, Any]:
    """登记补课场次后，把与原课取证冲突的待办标记为“冲突待选择”。

    只认补课记录显式挂接的原课场次，不按教师姓名或课程名称匹配：
    周四上午和下午是同一教师同名课，按名称匹配会把两场反馈合到一起。
    """
    makeup = find_session(makeup_session_id)
    if makeup is None:
        raise ValueError(f"补课场次 #{makeup_session_id} 不存在")
    if not makeup.get("makeupOf"):
        raise ValueError(f"观摩场次 #{makeup_session_id} 不是补课记录，缺少原课场次")
    original = find_session(int(makeup["makeupOf"]))
    if original is None:
        raise ValueError(f"补课场次 #{makeup_session_id} 关联的原课场次不存在")

    # 只影响被补的原课场次及其待办，不按教师/课程名跨场次匹配。
    todos = [
        row for row in store.rows(TODO_MODULE)
        if int(row.get("sessionId", 0)) == int(original["id"])
        or int(row.get("sourceSessionId", 0)) == int(original["id"])
    ]
    if not todos:
        raise ValueError(f"原课场次 #{original['id']} 没有取证待办，无需标记冲突")

    conflicted = []
    for todo in todos:
        if todo.get("status") == TODO_STATUS_DONE:
            continue
        conflict_note = next(
            (row.get("conflictNote") for row in session_evidence(int(original["id"])) if row.get("conflictNote")),
            "",
        )
        reason = (
            conflict_note
            or f"补课场次 #{makeup_session_id} 重讲了原课同一教学内容，补课材料与原课取证结论不一致"
        )
        todo["conflict"] = {
            "makeupSessionId": makeup_session_id,
            "hard": True,
            "canContinueWithOriginal": False,
            "requiredAction": "switch_to_makeup",
            "reasons": [reason],
            "summary": "手上的意见不能按原课取证继续填写，需转到补课材料再提交",
            "resolvedChoice": "",
            "resolvedBy": "",
            "resolvedAt": "",
        }
        todo["relatedMakeupSessionId"] = makeup_session_id
        todo["status"] = TODO_STATUS_CONFLICT
        conflicted.append(todo)

    if not conflicted:
        raise ValueError(f"原课场次 #{original['id']} 的取证待办均已完成，补课不影响已签收的反馈")
    return {
        "makeupSessionId": makeup_session_id,
        "originalSessionId": int(original["id"]),
        "conflictedTodoIds": [int(row["id"]) for row in conflicted],
        "todos": [_todo_brief(row) for row in conflicted],
    }
