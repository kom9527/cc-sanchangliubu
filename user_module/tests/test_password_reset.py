"""
测试密码重置功能 — 请求、验证、执行、清理
"""

import re
from datetime import datetime, timedelta, UTC

import pytest
from sqlalchemy import select

from auth.auth import register_user, verify_password, login_user
from auth.password_reset import (
    request_password_reset,
    verify_reset_token,
    execute_password_reset,
    cleanup_expired_tokens,
)
from models.reset_token import ResetToken
from models.user import User


class TestRequestPasswordReset:
    """请求密码重置测试"""

    def test_request_for_existing_email(self, db):
        """测试已有邮箱请求重置成功"""
        register_user(db, "reset_user1", "reset1@shu.han", "OldPass2024!")
        token = request_password_reset(db, "reset1@shu.han")

        assert token is not None
        assert len(token) == 32  # Base32 20 bytes → 32 chars

    def test_request_for_nonexistent_email(self, db):
        """测试不存在邮箱不泄露信息"""
        token = request_password_reset(db, "ghost@shu.han")
        assert token is None

    def test_second_request_invalidates_first(self, db):
        """测试第二次请求使第一个令牌失效"""
        register_user(db, "reset_user2", "reset2@shu.han", "OldPass2024!")

        token1 = request_password_reset(db, "reset2@shu.han")
        token2 = request_password_reset(db, "reset2@shu.han")

        # token1 应该已被标记为使用
        assert verify_reset_token(db, token1) is None
        # token2 应该有效
        assert verify_reset_token(db, token2) is not None

    def test_token_is_base32_format(self, db):
        """测试令牌是纯 Base32 格式（无 = 填充，无特殊字符）"""
        register_user(db, "reset_user3", "reset3@shu.han", "OldPass2024!")
        token = request_password_reset(db, "reset3@shu.han")

        assert re.match(r'^[A-Z2-7]+$', token), f"令牌格式不正确: {token}"


class TestVerifyResetToken:
    """验证重置令牌测试"""

    def test_valid_token_returns_user_id(self, db):
        """测试有效令牌返回用户 ID"""
        user = register_user(db, "reset_user4", "reset4@shu.han", "OldPass2024!")
        token = request_password_reset(db, "reset4@shu.han")

        user_id = verify_reset_token(db, token)
        assert user_id == user.id

    def test_invalid_token_returns_none(self, db):
        """测试无效令牌返回 None"""
        assert verify_reset_token(db, "INVALIDTOKEN12345678901234567890") is None

    def test_used_token_returns_none(self, db):
        """测试已使用的令牌返回 None"""
        register_user(db, "reset_user5", "reset5@shu.han", "OldPass2024!")
        token = request_password_reset(db, "reset5@shu.han")

        # 执行重置
        execute_password_reset(db, token, "NewPass2024!")
        # 再次验证应失败
        assert verify_reset_token(db, token) is None


class TestExecutePasswordReset:
    """执行密码重置测试"""

    def test_reset_success(self, db):
        """测试密码重置成功"""
        register_user(db, "reset_user6", "reset6@shu.han", "OldPass2024!")
        token = request_password_reset(db, "reset6@shu.han")

        result = execute_password_reset(db, token, "NewSecurePass2024!")
        assert result is True

        # 验证新密码已生效
        user = db.execute(
            select(User).where(User.username == "reset_user6")
        ).scalars().first()
        assert verify_password("NewSecurePass2024!", user.hashed_password)

    def test_reset_with_invalid_token(self, db):
        """测试无效令牌重置失败"""
        result = execute_password_reset(db, "INVALID_TOKEN_HERE_1234567890", "NewPass!")
        assert result is False

    def test_cannot_reuse_token(self, db):
        """测试令牌不能重复使用"""
        register_user(db, "reset_user7", "reset7@shu.han", "OldPass2024!")
        token = request_password_reset(db, "reset7@shu.han")

        # 第一次成功
        assert execute_password_reset(db, token, "FirstNewPass2024!") is True
        # 第二次失败
        assert execute_password_reset(db, token, "SecondNewPass2024!") is False

    def test_login_after_reset(self, db):
        """测试重置后可用新密码登录"""
        register_user(db, "reset_user8", "reset8@shu.han", "OldPass2024!")
        token = request_password_reset(db, "reset8@shu.han")
        execute_password_reset(db, token, "NewLoginPass2024!")

        # 旧密码登录失败
        assert login_user(db, "reset_user8", "OldPass2024!") is None
        # 新密码登录成功
        result_new = login_user(db, "reset_user8", "NewLoginPass2024!")
        assert result_new is not None
        assert "access_token" in result_new


class TestResetTokenModel:
    """重置令牌模型测试 — 使用 naive UTC 以兼容 SQLite"""

    def test_token_expiry(self, db):
        """测试令牌过期判断"""
        token = ResetToken(
            token="TESTTOKEN12345678901234567890",
            user_id=1,
            expires_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=1),
        )
        assert token.is_expired is True
        assert token.is_valid is False

    def test_token_valid(self, db):
        """测试有效令牌"""
        token = ResetToken(
            token="VALIDTOKEN12345678901234567890",
            user_id=1,
            expires_at=datetime.now(UTC).replace(tzinfo=None) + timedelta(minutes=10),
        )
        assert token.is_expired is False
        assert token.is_valid is True

    def test_used_token_not_valid(self, db):
        """测试已使用令牌无效"""
        token = ResetToken(
            token="USEDTOKEN12345678901234567890",
            user_id=1,
            is_used=True,
            expires_at=datetime.now(UTC).replace(tzinfo=None) + timedelta(minutes=10),
        )
        assert token.is_valid is False


class TestCleanupExpiredTokens:
    """清理过期令牌测试"""

    def test_cleanup_removes_expired(self, db):
        """测试清理删除过期令牌"""
        from models.user import User
        user = User(username="cleanup_user", email="cleanup@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        expired = ResetToken(
            token="EXPIREDTOKEN123456789012345678",
            user_id=user.id,
            expires_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=1),
        )
        db.add(expired)

        valid = ResetToken(
            token="VALIDTOKEN12345678901234567890",
            user_id=user.id,
            expires_at=datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=1),
        )
        db.add(valid)
        db.commit()

        count = cleanup_expired_tokens(db)
        assert count == 1

        # 验证有效令牌还在
        remaining = db.execute(
            select(ResetToken).where(ResetToken.token == "VALIDTOKEN12345678901234567890")
        ).scalars().first()
        assert remaining is not None
