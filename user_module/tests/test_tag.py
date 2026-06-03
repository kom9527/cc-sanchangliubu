"""
标签系统 · 测试套件
===================
覆盖：标签CRUD、关联操作、筛选统计、边界条件
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from models.tag import Tag, MemoTag
from models.memo import Memo
from models.user import User
from services.tag_service import TagService
from auth.auth import register_user


# ── Fixtures ────────────────────────────────────────────────

@pytest.fixture
def tag_svc(db_session):
    """返回 TagService 实例。"""
    return TagService(db_session)


@pytest.fixture
def test_user(db_session):
    """创建测试用户。"""
    try:
        user = register_user(db_session, "tagtest", "tagtest@test.com", "Password123!")
        return user
    except Exception:
        from models.user import User as U
        return db_session.query(U).filter(U.username == "tagtest").first()


@pytest.fixture
def test_memo(db_session, test_user):
    """创建测试备忘录。"""
    memo = Memo(user_id=test_user.id, title="标签测试备忘录", content="用于标签系统测试")
    db_session.add(memo)
    db_session.commit()
    db_session.refresh(memo)
    return memo


# ── 标签 CRUD ───────────────────────────────────────────────

class TestTagCRUD:
    """标签基本 CRUD 操作。"""

    def test_create_tag(self, tag_svc):
        result = tag_svc.create_tag("紧急")
        assert result["status"] == "created"
        assert result["tag"]["name"] == "紧急"
        assert result["tag"]["id"] is not None

    def test_create_duplicate_tag(self, tag_svc):
        tag_svc.create_tag("工作")
        result = tag_svc.create_tag("工作")
        assert result["status"] == "exists"

    def test_create_tag_trim_whitespace(self, tag_svc):
        result = tag_svc.create_tag("  重要  ")
        assert result["tag"]["name"] == "重要"

    def test_create_tag_max_length(self, tag_svc):
        """标签名超过20字符自动截断。"""
        result = tag_svc.create_tag("a" * 30)
        assert len(result["tag"]["name"]) == 20

    def test_create_tag_empty(self, tag_svc):
        with pytest.raises(ValueError, match="标签名不能为空"):
            tag_svc.create_tag("")

    def test_list_tags(self, tag_svc):
        tag_svc.create_tag("A标签")
        tag_svc.create_tag("B标签")
        tags = tag_svc.list_tags()
        assert len(tags) >= 2

    def test_get_tag(self, tag_svc):
        r = tag_svc.create_tag("个人")
        tag = tag_svc.get_tag(r["tag"]["id"])
        assert tag is not None
        assert tag["name"] == "个人"

    def test_get_tag_not_found(self, tag_svc):
        assert tag_svc.get_tag(99999) is None

    def test_get_tag_by_name(self, tag_svc):
        tag_svc.create_tag("项目")
        tag = tag_svc.get_tag_by_name("项目")
        assert tag is not None

    def test_delete_tag(self, tag_svc):
        r = tag_svc.create_tag("临时")
        assert tag_svc.delete_tag(r["tag"]["id"]) is True
        assert tag_svc.get_tag(r["tag"]["id"]) is None

    def test_delete_nonexistent_tag(self, tag_svc):
        assert tag_svc.delete_tag(99999) is False


# ── 备忘录-标签关联 ─────────────────────────────────────────

class TestMemoTagLink:
    """标签与备忘录的关联操作。"""

    def test_add_tag_to_memo(self, tag_svc, test_memo):
        r = tag_svc.create_tag("测试标签")
        result = tag_svc.add_tag_to_memo(test_memo.id, r["tag"]["id"])
        assert result["status"] == "linked"

    def test_add_duplicate_link(self, tag_svc, test_memo):
        r = tag_svc.create_tag("重复标签")
        tag_svc.add_tag_to_memo(test_memo.id, r["tag"]["id"])
        result = tag_svc.add_tag_to_memo(test_memo.id, r["tag"]["id"])
        assert result["status"] == "already_linked"

    def test_add_tag_to_nonexistent_memo(self, tag_svc):
        r = tag_svc.create_tag("孤立标签")
        with pytest.raises(ValueError, match="备忘录不存在"):
            tag_svc.add_tag_to_memo(99999, r["tag"]["id"])

    def test_remove_tag_from_memo(self, tag_svc, test_memo):
        r = tag_svc.create_tag("可移除")
        tag_svc.add_tag_to_memo(test_memo.id, r["tag"]["id"])
        assert tag_svc.remove_tag_from_memo(test_memo.id, r["tag"]["id"]) is True

    def test_remove_nonexistent_link(self, tag_svc, test_memo):
        assert tag_svc.remove_tag_from_memo(test_memo.id, 99999) is False

    def test_get_tags_for_memo(self, tag_svc, test_memo):
        r1 = tag_svc.create_tag("标签1")
        r2 = tag_svc.create_tag("标签2")
        tag_svc.add_tag_to_memo(test_memo.id, r1["tag"]["id"])
        tag_svc.add_tag_to_memo(test_memo.id, r2["tag"]["id"])
        tags = tag_svc.get_tags_for_memo(test_memo.id)
        assert len(tags) == 2

    def test_cascade_delete_tag_removes_links(self, tag_svc, test_memo):
        """删除标签时自动清除关联。"""
        r = tag_svc.create_tag("待删除")
        tag_svc.add_tag_to_memo(test_memo.id, r["tag"]["id"])
        tag_svc.delete_tag(r["tag"]["id"])
        tags = tag_svc.get_tags_for_memo(test_memo.id)
        assert all(t["id"] != r["tag"]["id"] for t in tags)


# ── 筛选与统计 ──────────────────────────────────────────────

class TestFilterAndStats:
    """按标签筛选与统计。"""

    def test_get_memos_by_tag(self, tag_svc, test_user, test_memo):
        r = tag_svc.create_tag("筛选标签")
        tag_svc.add_tag_to_memo(test_memo.id, r["tag"]["id"])
        memos = tag_svc.get_memos_by_tag(r["tag"]["id"])
        assert len(memos) >= 1
        assert memos[0]["id"] == test_memo.id

    def test_get_memos_by_nonexistent_tag(self, tag_svc):
        assert tag_svc.get_memos_by_tag(99999) == []

    def test_count_memos_by_tag(self, tag_svc, test_memo):
        r = tag_svc.create_tag("统计标签")
        tag_svc.add_tag_to_memo(test_memo.id, r["tag"]["id"])
        stats = tag_svc.count_memos_by_tag()
        stat_tags = {s["tag_name"]: s["memo_count"] for s in stats}
        assert stat_tags.get("统计标签", 0) >= 1

    def test_tag_stats(self, tag_svc):
        stats = tag_svc.tag_stats()
        assert "total_tags" in stats
        assert "total_links" in stats
        assert "by_tag" in stats

    def test_filter_memo_with_multiple_tags(self, tag_svc, test_memo):
        r1 = tag_svc.create_tag("多标签A")
        r2 = tag_svc.create_tag("多标签B")
        tag_svc.add_tag_to_memo(test_memo.id, r1["tag"]["id"])
        tag_svc.add_tag_to_memo(test_memo.id, r2["tag"]["id"])
        tags = tag_svc.get_tags_for_memo(test_memo.id)
        assert len(tags) == 2


# ── 边界条件 ────────────────────────────────────────────────

class TestEdgeCases:
    """边界条件测试。"""

    def test_tag_name_exactly_20_chars(self, tag_svc):
        name = "a" * 20
        result = tag_svc.create_tag(name)
        assert len(result["tag"]["name"]) == 20

    def test_tag_name_with_special_chars(self, tag_svc):
        result = tag_svc.create_tag("Bug/紧急!")
        assert result["status"] == "created"

    def test_tag_name_unicode(self, tag_svc):
        result = tag_svc.create_tag("日本語タグ")
        assert result["tag"]["name"] == "日本語タグ"

    def test_empty_db_stats(self, tag_svc):
        """空库统计不报错。"""
        stats = tag_svc.tag_stats()
        assert stats["total_tags"] >= 0
