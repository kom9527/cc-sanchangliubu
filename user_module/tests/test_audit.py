"""
测试审计日志 — 记录、查询、筛选、分页、清理
"""

from datetime import datetime, UTC, timedelta

import pytest
from sqlalchemy import select

from models.user import User
from models.audit_log import (
    AuditLog,
    ACTION_LOGIN,
    ACTION_CREATE_MEMO,
    ACTION_UPDATE_MEMO,
    ACTION_DELETE_MEMO,
    ACTION_EXPORT_DATA,
)
from services.audit_service import record_log, query_logs, cleanup_old_logs, count_logs


def _make_user(db, name, admin=False):
    user = User(username=name, email=f"{name}@shu.han", hashed_password="x", is_admin=admin)
    db.add(user)
    db.commit()
    return user


class TestRecordLog:
    """记录审计日志测试"""

    def test_record_login(self, db):
        """测试记录登录操作"""
        user = _make_user(db, "audit_user1")
        log = record_log(db, user.id, ACTION_LOGIN)

        assert log.id is not None
        assert log.user_id == user.id
        assert log.action == ACTION_LOGIN
        assert log.ip_address == "127.0.0.1"
        assert log.created_at is not None

    def test_record_create_memo(self, db):
        """测试记录创建备忘录"""
        user = _make_user(db, "audit_user2")
        log = record_log(db, user.id, ACTION_CREATE_MEMO, target_id=42, target_type="memo")

        assert log.action == ACTION_CREATE_MEMO
        assert log.target_id == 42
        assert log.target_type == "memo"

    def test_record_with_custom_ip(self, db):
        """测试记录自定义 IP"""
        user = _make_user(db, "audit_user3")
        log = record_log(db, user.id, ACTION_LOGIN, ip_address="192.168.1.100")

        assert log.ip_address == "192.168.1.100"

    def test_record_multiple_actions(self, db):
        """测试记录多条操作"""
        user = _make_user(db, "audit_user4")
        record_log(db, user.id, ACTION_LOGIN)
        record_log(db, user.id, ACTION_CREATE_MEMO, target_id=1, target_type="memo")
        record_log(db, user.id, ACTION_EXPORT_DATA)

        assert count_logs(db) == 3

    def test_to_dict(self, db):
        """测试 to_dict 序列化"""
        user = _make_user(db, "audit_user5")
        log = record_log(db, user.id, ACTION_LOGIN)
        d = log.to_dict()

        assert d["user_id"] == user.id
        assert d["action"] == ACTION_LOGIN
        assert d["ip_address"] == "127.0.0.1"
        assert "created_at" in d


class TestQueryLogs:
    """查询审计日志测试"""

    def test_query_all(self, db):
        """测试查询全部日志"""
        user = _make_user(db, "audit_user6")
        for i in range(3):
            record_log(db, user.id, ACTION_CREATE_MEMO, target_id=i, target_type="memo")

        result = query_logs(db)
        assert result["total"] == 3
        assert len(result["logs"]) == 3

    def test_query_filter_by_user(self, db):
        """测试按用户筛选"""
        user1 = _make_user(db, "audit_user7")
        user2 = _make_user(db, "audit_user8")
        record_log(db, user1.id, ACTION_LOGIN)
        record_log(db, user2.id, ACTION_LOGIN)

        result = query_logs(db, user_id=user1.id)
        assert result["total"] == 1
        assert result["logs"][0]["user_id"] == user1.id

    def test_query_filter_by_action(self, db):
        """测试按操作类型筛选"""
        user = _make_user(db, "audit_user9")
        record_log(db, user.id, ACTION_LOGIN)
        record_log(db, user.id, ACTION_CREATE_MEMO, target_id=1, target_type="memo")
        record_log(db, user.id, ACTION_EXPORT_DATA)

        result = query_logs(db, action=ACTION_LOGIN)
        assert result["total"] == 1
        assert result["logs"][0]["action"] == ACTION_LOGIN

    def test_query_filter_by_time_range(self, db):
        """测试按时间范围筛选"""
        user = _make_user(db, "audit_user10")

        # 创建一条日志后，用时间范围过滤
        record_log(db, user.id, ACTION_LOGIN)

        now = datetime.now(UTC).replace(tzinfo=None)
        since = now - timedelta(minutes=5)
        until = now + timedelta(minutes=5)

        result = query_logs(db, since=since, until=until)
        assert result["total"] == 1

        # 未来时间范围应找不到
        result2 = query_logs(db, since=now + timedelta(hours=1), until=now + timedelta(hours=2))
        assert result2["total"] == 0

    def test_query_combined_filters(self, db):
        """测试组合筛选"""
        user = _make_user(db, "audit_user11")
        record_log(db, user.id, ACTION_LOGIN)
        record_log(db, user.id, ACTION_CREATE_MEMO, target_id=1, target_type="memo")
        record_log(db, user.id, ACTION_EXPORT_DATA)

        result = query_logs(db, user_id=user.id, action=ACTION_CREATE_MEMO)
        assert result["total"] == 1
        assert result["logs"][0]["action"] == ACTION_CREATE_MEMO

    def test_pagination(self, db):
        """测试分页"""
        user = _make_user(db, "audit_user12")
        for i in range(10):
            record_log(db, user.id, ACTION_CREATE_MEMO, target_id=i, target_type="memo")

        # 第一页 3 条
        page1 = query_logs(db, page=1, page_size=3)
        assert page1["total"] == 10
        assert len(page1["logs"]) == 3

        # 第四页 3 条，应只剩 1 条
        page4 = query_logs(db, page=4, page_size=3)
        assert len(page4["logs"]) == 1

    def test_empty_result(self, db):
        """测试空结果"""
        result = query_logs(db)
        assert result["total"] == 0
        assert result["logs"] == []


class TestCleanup:
    """清理审计日志测试"""

    def test_cleanup_old_logs(self, db):
        """测试清理过期日志"""
        user = _make_user(db, "audit_user13")

        # 创建一条"旧"日志——手动改 created_at
        log = AuditLog(
            user_id=user.id,
            action=ACTION_LOGIN,
            created_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(days=100),
        )
        db.add(log)
        db.commit()

        # 创建一条新日志
        record_log(db, user.id, ACTION_CREATE_MEMO, target_id=1, target_type="memo")

        assert count_logs(db) == 2

        removed = cleanup_old_logs(db, days=90)
        assert removed == 1
        assert count_logs(db) == 1

    def test_cleanup_nothing_when_all_fresh(self, db):
        """测试无过期日志时不误删"""
        user = _make_user(db, "audit_user14")
        record_log(db, user.id, ACTION_LOGIN)
        record_log(db, user.id, ACTION_CREATE_MEMO, target_id=1, target_type="memo")

        removed = cleanup_old_logs(db, days=90)
        assert removed == 0
        assert count_logs(db) == 2


class TestAuditLogModel:
    """审计日志模型测试"""

    def test_repr(self, db):
        """测试 __repr__"""
        user = _make_user(db, "audit_user15")
        log = record_log(db, user.id, ACTION_LOGIN)
        r = repr(log)
        assert "AuditLog" in r
        assert ACTION_LOGIN in r

    def test_foreign_key_constraint(self, db):
        """测试外键约束"""
        log = AuditLog(user_id=99999, action=ACTION_LOGIN)
        db.add(log)
        with pytest.raises(Exception):
            db.commit()
        db.rollback()


class TestIntegrationWithServices:
    """与服务层的集成测试 — 验证埋点真实生效"""

    def test_login_records_audit(self, db):
        """测试登录操作自动记录审计日志"""
        from auth.auth import register_user, login_user

        register_user(db, "audit_int1", "int1@shu.han", "Pass123!")
        result = login_user(db, "audit_int1", "Pass123!")

        assert result is not None

        # 验证审计日志已记录
        audit_result = query_logs(db, user_id=result["user_id"], action=ACTION_LOGIN)
        assert audit_result["total"] == 1

    def test_create_memo_records_audit(self, db):
        """测试创建备忘录自动记录审计日志"""
        from services.memo_service import create_memo

        user = _make_user(db, "audit_int2")
        memo = create_memo(db, user.id, "审计测试", "内容")

        result = query_logs(db, user_id=user.id, action=ACTION_CREATE_MEMO)
        assert result["total"] == 1
        assert result["logs"][0]["target_id"] == memo.id

    def test_update_memo_records_audit(self, db):
        """测试更新备忘录自动记录审计日志"""
        from services.memo_service import create_memo, update_memo

        user = _make_user(db, "audit_int3")
        memo = create_memo(db, user.id, "旧标题", "旧内容")
        update_memo(db, memo.id, title="新标题")

        result = query_logs(db, user_id=user.id, action=ACTION_UPDATE_MEMO)
        assert result["total"] == 1
        assert result["logs"][0]["target_id"] == memo.id

    def test_delete_memo_records_audit(self, db):
        """测试删除备忘录自动记录审计日志"""
        from services.memo_service import create_memo, delete_memo

        user = _make_user(db, "audit_int4")
        memo = create_memo(db, user.id, "待删备忘录", "内容")
        memo_id = memo.id
        delete_memo(db, memo_id)

        result = query_logs(db, user_id=user.id, action=ACTION_DELETE_MEMO)
        assert result["total"] == 1
        assert result["logs"][0]["target_id"] == memo_id

    def test_export_records_audit(self, db):
        """测试导出操作自动记录审计日志"""
        from services.export_service import request_export, execute_export
        from services.memo_service import seed_demo_memos

        user = _make_user(db, "audit_int5")
        seed_demo_memos(db, user.id)

        export_result = request_export(db, user.id)
        execute_export(db, export_result["token"])

        result = query_logs(db, user_id=user.id, action=ACTION_EXPORT_DATA)
        assert result["total"] == 1

    def test_full_audit_trail(self, db):
        """测试完整审计轨迹：登录 → 创建 → 修改 → 删除 → 导出"""
        from auth.auth import register_user, login_user
        from services.memo_service import create_memo, update_memo, delete_memo, seed_demo_memos
        from services.export_service import request_export, execute_export

        # 注册并登录
        user = register_user(db, "audit_full", "full@shu.han", "Pass123!")
        login_user(db, "audit_full", "Pass123!")

        # CRUD
        memo = create_memo(db, user.id, "全流程测试", "内容")
        update_memo(db, memo.id, title="修改后标题")
        delete_memo(db, memo.id)

        # 导出
        seed_demo_memos(db, user.id)
        export_result = request_export(db, user.id)
        execute_export(db, export_result["token"])

        # 验证
        # 1(login) + 1(create) + 1(update) + 1(delete) + 5(seed_memos) + 1(export) = 10
        all_logs = query_logs(db, user_id=user.id)
        assert all_logs["total"] == 10

        actions = [log["action"] for log in all_logs["logs"]]
        assert ACTION_LOGIN in actions
        assert ACTION_CREATE_MEMO in actions
        assert ACTION_UPDATE_MEMO in actions
        assert ACTION_DELETE_MEMO in actions
        assert ACTION_EXPORT_DATA in actions
