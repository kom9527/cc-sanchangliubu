"""
测试数据导出功能 — 令牌生成、一次性使用、过期、频率限制、锁定
"""

import time
from datetime import datetime, UTC, timedelta

import pytest
from sqlalchemy import select

from models.user import User
from models.export_token import ExportToken
from models.export_request import ExportRequest
from services.memo_service import seed_demo_memos, get_memos_by_user
from services.export_service import request_export, execute_export
from services.rate_limiter import (
    check_and_record_export_request,
    cleanup_old_requests,
    EXPORT_MAX_REQUESTS,
)


def _make_user(db, name, email="test@shu.han"):
    """快捷创建用户"""
    user = User(username=name, email=email, hashed_password="x")
    db.add(user)
    db.commit()
    return user


class TestRequestExport:
    """请求导出测试"""

    def test_request_success(self, db):
        """测试成功请求导出"""
        user = _make_user(db, "exp_user1")
        seed_demo_memos(db, user_id=user.id)

        result = request_export(db, user.id)
        assert result["success"] is True
        assert result["token"] is not None
        assert len(result["token"]) == 52  # Base32 32 bytes
        assert result["error"] is None

    def test_request_nonexistent_user(self, db):
        """测试不存在用户请求导出"""
        result = request_export(db, 99999)
        assert result["success"] is False
        assert "不存在" in result["error"]

    def test_second_request_invalidates_first_token(self, db):
        """测试第二次请求作废第一个令牌"""
        user = _make_user(db, "exp_user2")
        seed_demo_memos(db, user_id=user.id)

        r1 = request_export(db, user.id)
        r2 = request_export(db, user.id)

        # 第一个令牌应失效
        export1 = execute_export(db, r1["token"])
        assert export1["success"] is False
        assert "已被使用" in export1["error"]

        # 第二个令牌应有效
        export2 = execute_export(db, r2["token"])
        assert export2["success"] is True


class TestExecuteExport:
    """执行导出测试"""

    def test_export_returns_json(self, db):
        """测试导出返回正确 JSON"""
        user = _make_user(db, "exp_user3")
        seed_demo_memos(db, user_id=user.id)

        result = request_export(db, user.id)
        export = execute_export(db, result["token"])

        assert export["success"] is True
        assert export["data"] is not None
        assert export["data"]["user"]["username"] == "exp_user3"
        assert export["data"]["total_memos"] == 5
        assert len(export["data"]["memos"]) == 5
        assert export["data"]["memos"][0]["title"] == "隆中对纪要"

    def test_export_empty_memos(self, db):
        """测试无备忘录时导出空列表"""
        user = _make_user(db, "exp_user4")
        # 不创建任何 memo

        result = request_export(db, user.id)
        export = execute_export(db, result["token"])

        assert export["success"] is True
        assert export["data"]["total_memos"] == 0
        assert export["data"]["memos"] == []

    def test_token_one_time_use(self, db):
        """测试令牌一次性使用"""
        user = _make_user(db, "exp_user5")
        seed_demo_memos(db, user_id=user.id)

        result = request_export(db, user.id)

        # 第一次使用成功
        e1 = execute_export(db, result["token"])
        assert e1["success"] is True

        # 第二次使用失败
        e2 = execute_export(db, result["token"])
        assert e2["success"] is False
        assert "已被使用" in e2["error"]

    def test_expired_token(self, db):
        """测试过期令牌被拒绝"""
        user = _make_user(db, "exp_user6")

        # 手动创建已过期的令牌
        from datetime import datetime, UTC, timedelta
        expired_token = ExportToken(
            token="EXPIREDTOKEN1234567890123456789012345678901234567890",
            user_id=user.id,
            expires_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=10),
        )
        db.add(expired_token)
        db.commit()

        export = execute_export(db, "EXPIREDTOKEN1234567890123456789012345678901234567890")
        assert export["success"] is False
        assert "过期" in export["error"]

    def test_invalid_token(self, db):
        """测试无效令牌被拒绝"""
        export = execute_export(db, "INVALIDTOKEN1234567890123456789012345678901234567890")
        assert export["success"] is False
        assert "无效" in export["error"]

    def test_export_does_not_leak_other_users_data(self, db):
        """测试导出不泄露其他用户数据"""
        user1 = _make_user(db, "exp_user7", "exp7@shu.han")
        user2 = _make_user(db, "exp_user8", "exp8@shu.han")

        seed_demo_memos(db, user_id=user1.id)
        seed_demo_memos(db, user_id=user2.id)

        result = request_export(db, user1.id)
        export = execute_export(db, result["token"])

        assert export["data"]["user"]["username"] == "exp_user7"
        assert export["data"]["total_memos"] == 5
        # 确认所有 memo 都属于 user1
        for m in export["data"]["memos"]:
            assert m["user_id"] == user1.id


class TestRateLimiting:
    """频率限制测试"""

    def test_under_limit_allowed(self, db):
        """测试未超限时允许"""
        user = _make_user(db, "rate_user1")
        for i in range(EXPORT_MAX_REQUESTS - 1):
            allowed, reason = check_and_record_export_request(db, user.id)
            assert allowed is True

    def test_exceed_limit_triggers_lock(self, db):
        """测试超限触发锁定"""
        user = _make_user(db, "rate_user2")
        # 快速请求 EXPORT_MAX_REQUESTS + 1 次
        for i in range(EXPORT_MAX_REQUESTS):
            allowed, reason = check_and_record_export_request(db, user.id)
            assert allowed is True, f"第 {i+1} 次应允许"

        # 第 EXPORT_MAX_REQUESTS+1 次应被拒绝
        allowed, reason = check_and_record_export_request(db, user.id)
        assert allowed is False
        assert "锁定" in reason

    def test_locked_user_cannot_export(self, db):
        """测试锁定用户无法导出"""
        user = _make_user(db, "rate_user3")
        seed_demo_memos(db, user_id=user.id)

        # 触发锁定
        for i in range(EXPORT_MAX_REQUESTS + 1):
            result = request_export(db, user.id)

        assert result["success"] is False
        assert "锁定" in result["error"]

    def test_request_export_respects_rate_limit(self, db):
        """测试 request_export 完整尊重频率限制"""
        user = _make_user(db, "rate_user4")
        seed_demo_memos(db, user_id=user.id)

        # 前 5 次应成功
        for i in range(EXPORT_MAX_REQUESTS):
            result = request_export(db, user.id)
            assert result["success"] is True, f"第 {i+1} 次请求应成功，但: {result['error']}"

        # 第 6 次应被拒
        result = request_export(db, user.id)
        assert result["success"] is False
        assert "锁定" in result["error"]


class TestCleanup:
    """清理旧记录测试"""

    def test_cleanup_removes_old(self, db):
        """测试清理删除旧记录"""
        user = _make_user(db, "cleanup_user1")

        from datetime import datetime, UTC, timedelta
        # 创建一条旧记录
        old = ExportRequest(
            user_id=user.id,
            requested_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=2),
        )
        db.add(old)

        # 创建一条新记录
        new = ExportRequest(user_id=user.id)
        db.add(new)
        db.commit()

        count = cleanup_old_requests(db)
        assert count == 1

        # 确认新记录还在
        remaining = db.execute(
            select(ExportRequest).where(ExportRequest.user_id == user.id)
        ).scalars().all()
        assert len(remaining) == 1
