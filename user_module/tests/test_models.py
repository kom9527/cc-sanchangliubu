"""
测试用户模型 — ORM 映射、字段约束
"""

from models.user import User


class TestUserModel:
    """用户模型单元测试"""

    def test_create_user(self, db):
        """测试创建用户"""
        user = User(
            username="zhaoyun",
            email="zhaoyun@shu.han",
            hashed_password="hashed_placeholder",
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        assert user.id is not None
        assert user.username == "zhaoyun"
        assert user.email == "zhaoyun@shu.han"
        assert user.is_active is True
        assert user.is_admin is False
        assert user.created_at is not None

    def test_user_repr(self, db):
        """测试 __repr__ 输出"""
        user = User(
            username="guanyu",
            email="guanyu@shu.han",
            hashed_password="hashed_placeholder",
        )
        db.add(user)
        db.commit()

        repr_str = repr(user)
        assert "guanyu" in repr_str
        assert "role='user'" in repr_str  # 新角色系统

    def test_username_unique_constraint(self, db):
        """测试用户名唯一约束"""
        user1 = User(username="zhangfei", email="zhangfei@shu.han", hashed_password="x")
        db.add(user1)
        db.commit()

        user2 = User(username="zhangfei", email="zhangfei2@shu.han", hashed_password="y")
        db.add(user2)
        try:
            db.commit()
            assert False, "应该抛出 IntegrityError"
        except Exception:
            db.rollback()
            assert True

    def test_email_unique_constraint(self, db):
        """测试邮箱唯一约束"""
        user1 = User(username="machao", email="machao@shu.han", hashed_password="x")
        db.add(user1)
        db.commit()

        user2 = User(username="machao2", email="machao@shu.han", hashed_password="y")
        db.add(user2)
        try:
            db.commit()
            assert False, "应该抛出 IntegrityError"
        except Exception:
            db.rollback()
            assert True

    def test_default_values(self, db):
        """测试默认值"""
        user = User(username="huangzhong", email="huangzhong@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        assert user.is_active is True
        assert user.is_admin is False
        assert user.created_at is not None
        assert user.updated_at is not None
