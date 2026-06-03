"""
测试认证系统 — 注册、登录、密码验证、JWT
"""

import pytest
from auth.auth import (
    hash_password,
    verify_password,
    register_user,
    login_user,
    get_current_user,
)
from services.user_service import get_user_by_username


class TestPasswordHashing:
    """密码哈希测试"""

    def test_hash_and_verify(self):
        """测试哈希和验证的正确性"""
        password = "WuHuJiangJun2024!"
        hashed = hash_password(password)

        assert hashed != password
        assert verify_password(password, hashed) is True

    def test_wrong_password_fails(self):
        """测试错误密码被拒绝"""
        hashed = hash_password("correct_password")
        assert verify_password("wrong_password", hashed) is False

    def test_hash_is_unique_per_call(self):
        """测试每次哈希结果不同（盐值随机）"""
        password = "same_password"
        hash1 = hash_password(password)
        hash2 = hash_password(password)

        assert hash1 != hash2  # 盐值不同
        assert verify_password(password, hash1) is True
        assert verify_password(password, hash2) is True


class TestUserRegistration:
    """用户注册测试"""

    def test_register_success(self, db):
        """测试成功注册"""
        user = register_user(db, "weiyan", "weiyan@shu.han", "Hanzhong2024!")
        assert user.id is not None
        assert user.username == "weiyan"
        assert user.is_admin is False

    def test_register_admin(self, db):
        """测试注册管理员"""
        user = register_user(db, "admin", "admin@shu.han", "AdminPass2024!", is_admin=True)
        assert user.is_admin is True

    def test_register_duplicate_username(self, db):
        """测试重复用户名被拒绝"""
        register_user(db, "jiangwei", "jiangwei@shu.han", "Tianshui2024!")
        with pytest.raises(ValueError, match="已被占用"):
            register_user(db, "jiangwei", "jiangwei2@shu.han", "password")

    def test_register_duplicate_email(self, db):
        """测试重复邮箱被拒绝"""
        register_user(db, "wangping", "wangping@shu.han", "Hanzhong2024!")
        with pytest.raises(ValueError, match="已被注册"):
            register_user(db, "wangping2", "wangping@shu.han", "password")

    def test_password_is_hashed_on_register(self, db):
        """测试注册时密码被哈希存储"""
        password = "SecretPass2024!"
        user = register_user(db, "liaohua", "liaohua@shu.han", password)

        assert user.hashed_password != password
        assert verify_password(password, user.hashed_password) is True


class TestLogin:
    """登录测试"""

    def test_login_success(self, db):
        """测试登录成功返回 token"""
        register_user(db, "guansuo", "guansuo@shu.han", "Jingzhou2024!")
        result = login_user(db, "guansuo", "Jingzhou2024!")

        assert result is not None
        assert "access_token" in result
        assert result["username"] == "guansuo"

    def test_login_wrong_password(self, db):
        """测试错误密码登录失败"""
        register_user(db, "zhangbao", "zhangbao@shu.han", "CorrectPass2024!")
        result = login_user(db, "zhangbao", "WrongPass2024!")

        assert result is None

    def test_login_nonexistent_user(self, db):
        """测试不存在用户登录失败"""
        result = login_user(db, "ghost_user", "any_password")
        assert result is None

    def test_login_inactive_user(self, db):
        """测试停用用户无法登录"""
        user = register_user(db, "guanxing", "guanxing@shu.han", "Password2024!")
        user.is_active = False
        db.commit()

        result = login_user(db, "guanxing", "Password2024!")
        assert result is None


class TestJWTToken:
    """JWT 令牌测试"""

    def test_token_roundtrip(self, db):
        """测试令牌签发和验证的完整回路"""
        user = register_user(db, "maliang", "maliang@shu.han", "JianGe2024!")
        login_result = login_user(db, "maliang", "JianGe2024!")

        current_user = get_current_user(db, login_result["access_token"])
        assert current_user is not None
        assert current_user.username == "maliang"
        assert current_user.id == user.id

    def test_invalid_token_returns_none(self, db):
        """测试无效令牌返回 None"""
        result = get_current_user(db, "invalid.token.here")
        assert result is None

    def test_token_contains_correct_claims(self, db):
        """测试令牌包含正确的声明"""
        from auth.jwt_handler import decode_access_token

        user = register_user(db, "jiangwan", "jiangwan@shu.han", "Chengdu2024!")
        login_result = login_user(db, "jiangwan", "Chengdu2024!")

        payload = decode_access_token(login_result["access_token"])
        assert payload["sub"] == str(user.id)
        assert payload["username"] == "jiangwan"
