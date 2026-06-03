"""
测试用户管理服务 — CRUD 操作
"""

import pytest
from auth.auth import register_user
from services.user_service import (
    get_user_by_id,
    get_user_by_username,
    list_users,
    update_user,
    update_nickname,
    delete_user,
    count_users,
)
from services.audit_service import query_logs
from models.audit_log import ACTION_UPDATE_NICKNAME


class TestGetUser:
    """查询用户测试"""

    def test_get_by_id_found(self, db):
        """测试按 ID 查询成功"""
        user = register_user(db, "fazheng", "fazheng@shu.han", "Yizhou2024!")
        found = get_user_by_id(db, user.id)
        assert found is not None
        assert found.username == "fazheng"

    def test_get_by_id_not_found(self, db):
        """测试按 ID 查询不存在"""
        found = get_user_by_id(db, 99999)
        assert found is None

    def test_get_by_username_found(self, db):
        """测试按用户名查询成功"""
        register_user(db, "mengda", "mengda@shu.han", "Shangyong2024!")
        found = get_user_by_username(db, "mengda")
        assert found is not None
        assert found.email == "mengda@shu.han"

    def test_get_by_username_not_found(self, db):
        """测试按用户名查询不存在"""
        found = get_user_by_username(db, "nonexistent")
        assert found is None


class TestListUsers:
    """用户列表测试"""

    def test_list_all(self, db):
        """测试列出所有用户"""
        for i in range(5):
            register_user(db, f"user_{i}", f"user_{i}@test.com", "pass123!")

        users = list_users(db)
        assert len(users) == 5

    def test_list_with_pagination(self, db):
        """测试分页查询"""
        for i in range(10):
            register_user(db, f"page_user_{i}", f"page_{i}@test.com", "pass123!")

        users = list_users(db, skip=0, limit=3)
        assert len(users) == 3

    def test_list_skip(self, db):
        """测试跳过前 N 条"""
        for i in range(5):
            register_user(db, f"skip_user_{i}", f"skip_{i}@test.com", "pass123!")

        users = list_users(db, skip=2, limit=10)
        assert len(users) == 3


class TestUpdateUser:
    """更新用户测试"""

    def test_update_email(self, db):
        """测试更新邮箱"""
        user = register_user(db, "masu", "masu@shu.han", "Jieting2024!")
        updated = update_user(db, user.id, email="masu_new@shu.han")

        assert updated is not None
        assert updated.email == "masu_new@shu.han"

    def test_update_password(self, db):
        """测试更新密码"""
        from auth.auth import verify_password

        user = register_user(db, "liyan", "liyan@shu.han", "OldPass2024!")
        updated = update_user(db, user.id, password="NewPass2024!")

        assert updated is not None
        assert verify_password("NewPass2024!", updated.hashed_password)

    def test_update_nonexistent_user(self, db):
        """测试更新不存在的用户"""
        result = update_user(db, 99999, email="ghost@shu.han")
        assert result is None

    def test_update_email_conflict(self, db):
        """测试更新为已存在的邮箱"""
        register_user(db, "yangyi", "yangyi@shu.han", "pass1!")
        user2 = register_user(db, "weiyan2", "weiyan2@shu.han", "pass2!")

        with pytest.raises(ValueError, match="已被其他用户使用"):
            update_user(db, user2.id, email="yangyi@shu.han")

    def test_deactivate_user(self, db):
        """测试停用用户"""
        user = register_user(db, "chenshi", "chenshi@shu.han", "Yongan2024!")
        updated = update_user(db, user.id, is_active=False)

        assert updated is not None
        assert updated.is_active is False


class TestDeleteUser:
    """删除用户测试"""

    def test_delete_existing(self, db):
        """测试删除存在的用户"""
        user = register_user(db, "gaoxiang", "gaoxiang@shu.han", "Hanzhong2024!")
        admin_del = register_user(db, 'del_adm_temp', 'deladm@t.com', 'Pass1!', is_admin=True); assert delete_user(db, user.id, actor=admin_del) is True
        assert get_user_by_id(db, user.id) is None

    def test_delete_nonexistent(self, db):
        """测试删除不存在的用户"""
        admin_del2 = register_user(db, 'del_adm2_temp', 'deladm2@t.com', 'Pass1!', is_admin=True); assert delete_user(db, 99999, actor=admin_del2) is False

    def test_delete_then_login_fails(self, db):
        """测试删除后无法登录"""
        user = register_user(db, "wuqian", "wuqian@shu.han", "Chengdu2024!")
        admin_del3 = register_user(db, 'del_adm3_temp', 'deladm3@t.com', 'Pass1!', is_admin=True); delete_user(db, user.id, actor=admin_del3)

        from auth.auth import login_user
        result = login_user(db, "wuqian", "Chengdu2024!")
        assert result is None


class TestCountUsers:
    """用户统计测试"""

    def test_count_zero(self, db):
        """测试空表统计"""
        assert count_users(db) == 0

    def test_count_after_registration(self, db):
        """测试注册后统计"""
        for i in range(3):
            register_user(db, f"count_user_{i}", f"count_{i}@test.com", "pass123!")
        assert count_users(db) == 3

    def test_count_after_delete(self, db):
        """测试删除后统计递减"""
        admin = register_user(db, "count_del_admin", "cdadmin@t.com", "Pass1!", is_admin=True)
        u1 = register_user(db, "keep_user", "keep@test.com", "pass123!")
        u2 = register_user(db, "del_user", "del@test.com", "pass123!")
        assert count_users(db) == 3  # admin + u1 + u2

        delete_user(db, u2.id, actor=admin)
        assert count_users(db) == 2  # admin + u1


class TestUpdateNickname:
    """昵称修改测试 — 正常路径、边界、权限、审计"""

    def test_update_own_nickname_success(self, db):
        """用户修改自己的昵称"""
        user = register_user(db, "zilong", "zilong@shu.han", "Changshan2024!")
        updated = update_nickname(db, user.id, "常山赵子龙", actor_id=user.id)

        assert updated is not None
        assert updated.nickname == "常山赵子龙"
        # 验证持久化
        fresh = get_user_by_id(db, user.id)
        assert fresh.nickname == "常山赵子龙"

    def test_nickname_strip_whitespace(self, db):
        """昵称首尾空格被去除"""
        user = register_user(db, "yunchang", "yunchang@shu.han", "Jingzhou2024!")
        updated = update_nickname(db, user.id, "  美髯公  ", actor_id=user.id)

        assert updated.nickname == "美髯公"

    def test_update_nickname_twice_overwrites(self, db):
        """第二次修改覆盖第一次"""
        user = register_user(db, "yide", "yide@shu.han", "Yanren2024!")
        update_nickname(db, user.id, "燕人张翼德", actor_id=user.id)
        update_nickname(db, user.id, "猛张飞", actor_id=user.id)

        fresh = get_user_by_id(db, user.id)
        assert fresh.nickname == "猛张飞"

    def test_nickname_empty_raises(self, db):
        """空昵称抛出 ValueError"""
        user = register_user(db, "mengqi", "mengqi@shu.han", "Xiliang2024!")
        with pytest.raises(ValueError, match="昵称不能为空"):
            update_nickname(db, user.id, "", actor_id=user.id)

    def test_nickname_only_spaces_raises(self, db):
        """纯空格昵称抛出 ValueError"""
        user = register_user(db, "hansheng", "hansheng@shu.han", "Changsha2024!")
        with pytest.raises(ValueError, match="昵称不能为空"):
            update_nickname(db, user.id, "     ", actor_id=user.id)

    def test_nickname_exceeds_50_chars_raises(self, db):
        """超过50字符抛出 ValueError"""
        user = register_user(db, "wenchang", "wenchang@shu.han", "Jiameng2024!")
        too_long = "A" * 51
        with pytest.raises(ValueError, match="昵称不能超过50字符"):
            update_nickname(db, user.id, too_long, actor_id=user.id)

    def test_nickname_at_50_chars_boundary(self, db):
        """恰好50字符的昵称可以设置"""
        user = register_user(db, "gongyou", "gongyou@shu.han", "Yizhou2024!")
        exactly_50 = "A" * 50
        updated = update_nickname(db, user.id, exactly_50, actor_id=user.id)

        assert updated.nickname == exactly_50
        assert len(updated.nickname) == 50

    def test_nickname_default_null(self, db):
        """新注册用户昵称默认为 None"""
        user = register_user(db, "zhicai", "zhicai@shu.han", "Wencheng2024!")
        assert user.nickname is None

    def test_nickname_audit_log_recorded(self, db):
        """昵称修改自动记录审计日志"""
        user = register_user(db, "yuanshu", "yuanshu@shu.han", "Runan2024!")
        update_nickname(db, user.id, "公路将军", actor_id=user.id)

        result = query_logs(db, user_id=user.id, action=ACTION_UPDATE_NICKNAME)
        assert result["total"] == 1
        entry = result["logs"][0]
        assert entry["user_id"] == user.id       # actor
        assert entry["target_id"] == user.id     # 目标是本人
        assert entry["target_type"] == "user"
        assert entry["action"] == ACTION_UPDATE_NICKNAME

    def test_nickname_audit_distinguishes_actor_and_target(self, db):
        """管理员修改他人昵称时，审计日志区分操作者与目标"""
        admin = register_user(db, "kongming", "kongming@shu.han", "Wolong2024!", is_admin=True)
        target = register_user(db, "weiyan", "weiyan@shu.han", "Hanzhong2024!")

        update_nickname(db, target.id, "文长", actor_id=admin.id)

        result = query_logs(db, action=ACTION_UPDATE_NICKNAME)
        assert result["total"] == 1
        entry = result["logs"][0]
        assert entry["user_id"] == admin.id       # actor
        assert entry["target_id"] == target.id    # target
