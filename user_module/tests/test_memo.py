"""
测试备忘录服务 — CRUD + 种子数据
"""

import pytest
from services.memo_service import (
    create_memo,
    get_memos_by_user,
    get_memo_by_id,
    update_memo,
    delete_memo,
    seed_demo_memos,
)
from models.user import User


class TestMemoCreate:
    """创建备忘录测试"""

    def test_create_memo(self, db):
        """测试创建备忘录"""
        user = User(username="memo_user1", email="memo1@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        memo = create_memo(db, user_id=user.id, title="测试标题", content="测试内容")
        assert memo.id is not None
        assert memo.title == "测试标题"
        assert memo.content == "测试内容"
        assert memo.user_id == user.id
        assert memo.created_at is not None

    def test_create_memo_empty_content(self, db):
        """测试创建无内容备忘录"""
        user = User(username="memo_user2", email="memo2@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        memo = create_memo(db, user_id=user.id, title="空备忘录")
        assert memo.content == ""

    def test_to_dict(self, db):
        """测试 to_dict 序列化"""
        user = User(username="memo_user3", email="memo3@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        memo = create_memo(db, user_id=user.id, title="导出测试", content="JSON内容")
        d = memo.to_dict()
        assert d["id"] == memo.id
        assert d["title"] == "导出测试"
        assert d["content"] == "JSON内容"
        assert d["user_id"] == user.id
        assert "created_at" in d
        assert "updated_at" in d


class TestMemoQuery:
    """查询备忘录测试"""

    def test_get_by_user(self, db):
        """测试按用户查询"""
        user = User(username="memo_user4", email="memo4@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        create_memo(db, user_id=user.id, title="A")
        create_memo(db, user_id=user.id, title="B")
        create_memo(db, user_id=user.id, title="C")

        memos = get_memos_by_user(db, user.id)
        assert len(memos) == 3

    def test_get_by_user_returns_only_own(self, db):
        """测试只返回该用户的备忘录"""
        user1 = User(username="memo_user5", email="memo5@shu.han", hashed_password="x")
        user2 = User(username="memo_user6", email="memo6@shu.han", hashed_password="x")
        db.add_all([user1, user2])
        db.commit()

        create_memo(db, user_id=user1.id, title="U1 Memo")
        create_memo(db, user_id=user2.id, title="U2 Memo")

        memos = get_memos_by_user(db, user1.id)
        assert len(memos) == 1
        assert memos[0].title == "U1 Memo"

    def test_get_by_id_found(self, db):
        """测试按 ID 查询成功"""
        user = User(username="memo_user7", email="memo7@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        memo = create_memo(db, user_id=user.id, title="Find Me")
        found = get_memo_by_id(db, memo.id)
        assert found is not None
        assert found.title == "Find Me"

    def test_get_by_id_not_found(self, db):
        """测试按 ID 查询不存在"""
        assert get_memo_by_id(db, 99999) is None


class TestMemoUpdate:
    """更新备忘录测试"""

    def test_update_title(self, db):
        """测试更新标题"""
        user = User(username="memo_user8", email="memo8@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        memo = create_memo(db, user_id=user.id, title="旧标题", content="内容")
        updated = update_memo(db, memo.id, title="新标题")
        assert updated is not None
        assert updated.title == "新标题"
        assert updated.content == "内容"  # 未改动

    def test_update_content(self, db):
        """测试更新内容"""
        user = User(username="memo_user9", email="memo9@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        memo = create_memo(db, user_id=user.id, title="标题", content="旧内容")
        updated = update_memo(db, memo.id, content="新内容")
        assert updated is not None
        assert updated.title == "标题"  # 未改动
        assert updated.content == "新内容"

    def test_update_nonexistent(self, db):
        """测试更新不存在的备忘录"""
        assert update_memo(db, 99999, title="X") is None


class TestMemoDelete:
    """删除备忘录测试"""

    def test_delete_existing(self, db):
        """测试删除存在的备忘录"""
        user = User(username="memo_user10", email="memo10@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        memo = create_memo(db, user_id=user.id, title="待删除")
        assert delete_memo(db, memo.id) is True
        assert get_memo_by_id(db, memo.id) is None

    def test_delete_nonexistent(self, db):
        """测试删除不存在的备忘录"""
        assert delete_memo(db, 99999) is False

    def test_cascade_delete_with_user(self, db):
        """测试删除用户时级联删除其备忘录"""
        user = User(username="memo_user11", email="memo11@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        create_memo(db, user_id=user.id, title="Cascade Test")
        db.delete(user)
        db.commit()

        memos = get_memos_by_user(db, user.id)
        assert len(memos) == 0


class TestSeedDemoMemos:
    """种子数据测试"""

    def test_seed_creates_five_memos(self, db):
        """测试种子数据生成 5 条备忘录"""
        user = User(username="seed_user", email="seed@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        memos = seed_demo_memos(db, user_id=user.id)
        assert len(memos) == 5
        assert memos[0].title == "隆中对纪要"
        assert memos[-1].title == "木牛流马设计稿"

    def test_seed_data_belongs_to_correct_user(self, db):
        """测试种子数据属于正确的用户"""
        user = User(username="seed_user2", email="seed2@shu.han", hashed_password="x")
        db.add(user)
        db.commit()

        seed_demo_memos(db, user_id=user.id)
        memos = get_memos_by_user(db, user.id)
        for m in memos:
            assert m.user_id == user.id
