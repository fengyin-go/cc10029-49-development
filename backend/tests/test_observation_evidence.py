"""观摩取证业务约束测试：场次区分、取证待办、补课冲突、单人和快照规则。"""
from __future__ import annotations

from copy import deepcopy

import pytest

from app.seed_evidence import AUXILIARY_TABLES, EVIDENCE_SEED_ROWS
from app.services import evidence
from app.services.feedback import FeedbackService
from app.store import store


def reset_evidence_tables() -> None:
    """只重置取证相关的辅助表，保持各业务模块原有示例数据不变。"""
    store.rows("observation_evidence")[:] = deepcopy(EVIDENCE_SEED_ROWS["observation_evidence"])
    store.rows("feedback_todo")[:] = deepcopy(EVIDENCE_SEED_ROWS["feedback_todo"])
    # 场次与反馈只保留取证示例数据，避免其他用例留下的记录干扰断言
    store.rows("observation")[:] = deepcopy(EVIDENCE_SEED_ROWS["observation"])
    store.rows("feedback")[:] = deepcopy(EVIDENCE_SEED_ROWS["feedback"])


@pytest.fixture(autouse=True)
def pristine_evidence() -> None:
    reset_evidence_tables()


def add_session(**overrides) -> dict:
    row = {
        "id": max((int(item.get("id", 0)) for item in store.rows("observation")), default=0) + 1,
        "status": "已提交",
        "pending": False,
        "abnormal": False,
        "教师姓名": "陈立",
        "课程名称": "数据结构",
        "授课日期": "2026-11-26",
        "观摩节次": "上午第1-2节",
        "教室编号": "A-301",
        "观摩人员": "王敏",
        "评分等级": "良好",
        "亮点摘要": "图结构课堂",
        "sessionType": "原课",
        "makeupOf": None,
        "makeupReason": "",
        "periodOrder": 1,
    }
    row.update(overrides)
    store.rows("observation").append(row)
    return row


def add_evidence(session_id: int, **overrides) -> dict:
    row = {
        "id": max((int(item.get("id", 0)) for item in store.rows("observation_evidence")), default=0) + 1,
        "sessionId": session_id,
        "type": "听课记录",
        "title": "听课记录",
        "summary": "课堂记录",
        "collector": "王敏",
        "recordedAt": "2026-11-26 09:40",
        "status": "可采用",
        "adoptedTodoId": None,
        "adoptedBy": "",
        "adoptedAt": "",
        "conflictNote": "",
    }
    row.update(overrides)
    store.rows("observation_evidence").append(row)
    return row


class TestSessionBoard:
    def test_same_name_different_periods_are_separate_sessions(self):
        board = evidence.build_board("2026-11-26")
        assert len(board["days"]) == 1
        sessions = board["days"][0]["sessions"]
        # 陈立同名课程在上午和下午各一场，不能合并
        chen = [row for row in sessions if row["教师姓名"] == "陈立"]
        assert len(chen) == 2
        assert {row["观摩节次"] for row in chen} == {"上午第1-2节", "下午第5-6节"}
        assert len({row["sessionKey"] for row in chen}) == 2

    def test_sessions_ordered_by_period(self):
        sessions = evidence.build_board("2026-11-26")["days"][0]["sessions"]
        assert [row["periodOrder"] for row in sessions] == [1, 2, 3]

    def test_session_shows_adoptable_evidence(self):
        board = evidence.build_board("2026-11-26")
        session = next(row for row in board["days"][0]["sessions"] if row["id"] == 101)
        adoptable_ids = {item["id"] for item in session["adoptableEvidence"]}
        assert {11, 13} <= adoptable_ids
        assert all(item["adoptable"] for item in session["adoptableEvidence"])

    def test_makeup_points_to_original_session(self):
        board = evidence.build_board("2026-11-26")
        makeup = next(row for row in board["days"][0]["sessions"] if row["id"] == 102)
        assert makeup["sessionType"] == "补课"
        assert makeup["makeupOf"] == 101
        assert makeup["originalSession"]["id"] == 101
        assert makeup["originalSession"]["sessionKey"] != makeup["sessionKey"]


class TestCollectEvidence:
    def test_collect_creates_feedback_todo_and_marks_evidence(self):
        result = evidence.collect(103, [17, 18], "张涛")
        todo = result["todo"]
        assert todo["status"] == evidence.TODO_STATUS_PENDING
        assert todo["signer"] == "李芳"
        feedback = result["feedback"]
        assert feedback["status"] == "待签收"
        assert feedback["adoptedEvidence"] == [17, 18]
        assert feedback["syncedTo"] == "李芳"
        for evidence_id in (17, 18):
            row = store.find("observation_evidence", evidence_id)
            assert row["status"] == "已采用"
            assert row["adoptedTodoId"] == todo["id"]

    def test_collect_rejects_inadoptable_evidence(self):
        with pytest.raises(ValueError, match="不可采用"):
            evidence.collect(101, [12], "王敏")  # #12 状态为待复核

    def test_collect_rejects_evidence_from_other_session(self):
        with pytest.raises(ValueError, match="不属于该观摩场次"):
            evidence.collect(101, [17], "王敏")

    def test_collect_requires_observer(self):
        with pytest.raises(ValueError, match="观摩员"):
            evidence.collect(103, [17], "  ")

    def test_evidence_cannot_be_adopted_twice(self):
        evidence.collect(103, [17], "张涛")
        with pytest.raises(ValueError, match="不能重复取证"):
            evidence.collect(103, [17], "张涛")

    def test_active_todo_blocks_second_collection_for_same_session(self):
        with pytest.raises(ValueError, match="未完成的取证待办"):
            evidence.collect(101, [13], "王敏")


class TestMakeupConflict:
    def test_open_todo_explains_original_cannot_continue(self):
        result = evidence.open_todo(1, "陈立")
        assert result["canContinueWithOriginal"] is False
        assert result["mustSwitchToMakeup"] is True
        assert "需转到补课材料" in result["message"]
        assert result["conflict"]["options"][0]["allowed"] is False
        assert result["conflict"]["options"][1]["allowed"] is True

    def test_cannot_continue_with_original_when_conflict_is_hard(self):
        with pytest.raises(ValueError, match="请转为补课材料"):
            evidence.resolve_choice(1, "original", "陈立")

    def test_switch_to_makeup_resyncs_evidence_to_signer(self):
        result = evidence.resolve_choice(1, "makeup", "陈立")
        todo = evidence.find_todo(1)
        assert todo["sessionId"] == 102
        assert todo["sessionKey"] == "陈立|数据结构|2026-11-26|下午第5-6节"
        assert set(todo["evidenceIds"]) <= {14, 15, 16}
        feedback = evidence.find_feedback(91)
        assert feedback["adoptedSessionId"] == 102
        assert feedback["adoptedEvidence"] == todo["evidenceIds"]
        assert feedback["syncedTo"] == "陈立"
        assert result["syncedEvidence"] == todo["evidenceIds"]

    def test_choose_makeup_requires_available_makeup_evidence(self):
        with pytest.raises(ValueError, match="不存在，无法转取补课材料"):
            evidence.resolve_choice(1, "makeup", "陈立", evidence_ids=[])
            evidence.find_todo(1)["conflict"]["makeupSessionId"] = 999
            evidence.resolve_choice(1, "makeup", "陈立", evidence_ids=[])

    def test_soft_conflict_can_continue_with_original(self):
        todo = evidence.find_todo(1)
        todo["conflict"]["hard"] = False
        todo["conflict"]["canContinueWithOriginal"] = True
        result = evidence.resolve_choice(1, "original", "陈立")
        assert result["todo"]["conflict"]["resolvedChoice"] == "original"
        assert result["todo"]["status"] == evidence.TODO_STATUS_PENDING

    def test_attach_makeup_only_marks_related_original_todo(self):
        result = evidence.attach_makeup(102)
        assert result["conflictedTodoIds"] == [1]
        conflict = evidence.find_todo(1)["conflict"]
        assert conflict["makeupSessionId"] == 102
        assert conflict["canContinueWithOriginal"] is False
        # 其他节次的记录不受影响
        assert evidence.find_todo(2).get("conflict") is None
        assert evidence.find_todo(2)["status"] == evidence.TODO_STATUS_DONE


class TestSingleCompletion:
    def test_only_one_person_completes_todo(self):
        evidence.resolve_choice(1, "makeup", "陈立")
        result = evidence.complete(1, "王敏")
        assert result["todo"]["completedBy"] == "王敏"
        with pytest.raises(ValueError, match="只允许一位人员"):
            evidence.complete(1, "张涛")

    def test_completion_blocked_until_conflict_resolved(self):
        with pytest.raises(ValueError, match="先重新打开待办"):
            evidence.complete(1, "王敏")

    def test_completion_syncs_signer(self):
        evidence.resolve_choice(1, "makeup", "陈立")
        result = evidence.complete(1, "王敏")
        assert result["syncedTo"] == "陈立"
        assert result["syncedEvidence"] == evidence.find_todo(1)["evidenceIds"]


class TestSignedFeedbackSnapshot:
    def test_signed_feedback_keeps_session_after_makeup(self):
        evidence.attach_makeup(102)
        feedback = evidence.find_feedback(90)
        assert feedback["status"] == "已签收"
        assert feedback["signedSessionId"] == 100
        assert feedback["signedEvidence"] == [19, 20]
        assert feedback["adoptedSessionId"] == 100

    def test_signing_freezes_session_snapshot(self):
        service = FeedbackService()
        evidence.collect(103, [17, 18], "张涛")
        feedback_id = next(
            int(row["id"]) for row in store.rows("feedback")
            if row.get("adoptedSessionId") == 103
        )
        service.run_action(feedback_id, "签收反馈")
        feedback = evidence.find_feedback(feedback_id)
        assert feedback["signedSessionId"] == 103
        assert feedback["signedEvidence"] == [17, 18]

        # 签收后转补课材料只登记同步历史，不改写已签收的指向
        todo_id = int(feedback["todoId"])
        evidence.find_todo(todo_id)["conflict"] = {
            "makeupSessionId": 102,
            "hard": True,
            "canContinueWithOriginal": False,
            "requiredAction": "switch_to_makeup",
            "reasons": ["补课重讲同一内容"],
            "summary": "需转到补课材料",
        }
        result = evidence.resolve_choice(todo_id, "makeup", "王敏")
        assert result["feedbackUpdated"] is False
        feedback = evidence.find_feedback(feedback_id)
        assert feedback["signedSessionId"] == 103
        assert feedback["adoptedSessionId"] == 103

    def test_sibling_session_untouched_by_conflict(self):
        evidence.attach_makeup(102)
        sibling = evidence.build_board("2026-11-26")["days"][0]["sessions"]
        sibling = next(row for row in sibling if row["id"] == 103)
        assert sibling["activeTodo"] is None
        assert sibling["adoptedEvidenceIds"] == []
        assert sibling["feedbackIds"] == []

    def test_auxiliary_tables_not_counted_as_modules(self):
        names = store.module_names()
        for table in AUXILIARY_TABLES:
            assert table not in names
        overview = store.overview()
        assert len(overview["modules"]) == 20
