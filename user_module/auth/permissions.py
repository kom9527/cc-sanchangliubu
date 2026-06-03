"""
权限控制系统 · 六部协同
======================
角色层级: user(0) < admin(1) < super_admin(2)

工部生成 · 兵部校验 · 礼部审核 · 刑部追踪 · 吏部记忆 · 户部计量
"""

import functools
import json
import logging
import time
import sys
import os
from typing import Optional, Dict, Any

from models.user import (
    ROLE_USER, ROLE_ADMIN, ROLE_SUPER_ADMIN, ROLE_HIERARCHY, User,
)

logger = logging.getLogger("permissions")

# ── 六部联动标记 ──────────────────────────────────────────────
_COLLABORATION_ENABLED = True


def _notify_beizhenfusi(action: str, details: Dict[str, Any]):
    """向北镇抚司发送事件（独立进程 stdin）。"""
    if not _COLLABORATION_ENABLED:
        return
    try:
        event = json.dumps({
            "tool": "permissions",
            "action": action,
            "result": details.get("result", "ok"),
            "details": details,
        }, ensure_ascii=False)
        # 静默发送，北镇抚司守护进程从 stdin 读取
        bzfs_pipe = os.environ.get("BEIZHENFUSI_PIPE")
        if bzfs_pipe:
            with open(bzfs_pipe, "a") as f:
                f.write(event + "\n")
    except Exception:
        pass  # 监察不可用不影响主流程


def _record_role_change(actor: User, target: User, old_role: str, new_role: str):
    """吏部联动：记录角色变更到记忆库。"""
    if not _COLLABORATION_ENABLED:
        return
    try:
        sys.path.insert(0, "/home/ubuntu/cc-project/ministry-of-personnel")
        from mem0_service import get_personnel
        mop = get_personnel()
        mop.add_memory(
            content=f"角色变更: {actor.username}({actor.role}) 将 "
                    f"{target.username} 的角色从 {old_role} 改为 {new_role}",
            category="experience",
            metadata={
                "type": "role_change",
                "actor_id": actor.id,
                "target_id": target.id,
                "old_role": old_role,
                "new_role": new_role,
            },
        )
    except Exception:
        pass


def _trace_role_change(actor: User, target: User, old_role: str, new_role: str):
    """刑部联动：OTel 审计追踪角色变更。"""
    if not _COLLABORATION_ENABLED:
        return
    try:
        sys.path.insert(0, "/home/ubuntu/cc-project/ministry-of-justice")
        from tracer import trace_llm_call
        trace_llm_call(
            model="permissions-engine",
            task_label="role_change",
            tokens_in=0, tokens_out=0,
            duration_ms=0,
            finish_reason="admin_action",
            metadata={
                "actor": actor.username,
                "target": target.username,
                "old_role": old_role,
                "new_role": new_role,
                "operation": "change_role",
            },
        )
    except Exception:
        pass


# ── 权限核心 ──────────────────────────────────────────────────

def require_role(*allowed_roles: str):
    """
    权限装饰器 · 工部生成
    --------------------
    要求调用者具备指定角色（含层级）。

    用法:
      @require_role(ROLE_ADMIN)
      def admin_only_action(user: User, ...): ...

      @require_role(ROLE_ADMIN, ROLE_SUPER_ADMIN)
      def multi_role_action(user: User, ...): ...
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(user: User, *args, **kwargs):
            # ── 礼部审核 ──
            _notify_beizhenfusi(
                f"require_role:{func.__name__}",
                {"user": user.username, "user_role": user.role,
                 "required_roles": list(allowed_roles), "result": "checking"}
            )

            for role in allowed_roles:
                if user.has_role(role):
                    _notify_beizhenfusi(
                        f"require_role:{func.__name__}",
                        {"user": user.username, "user_role": user.role,
                         "required_roles": list(allowed_roles), "result": "granted"}
                    )
                    return func(user, *args, **kwargs)

            # 越权拦截
            _notify_beizhenfusi(
                f"require_role:{func.__name__}",
                {"user": user.username, "user_role": user.role,
                 "required_roles": list(allowed_roles), "result": "denied"}
            )
            raise PermissionError(
                f"权限不足: {user.username}({user.role}) 需要角色 "
                f"{' 或 '.join(allowed_roles)}"
            )
        return wrapper
    return decorator


def check_role(user: User, required_role: str) -> bool:
    """检查用户是否满足角色要求。"""
    return user.has_role(required_role)


def check_can_manage(user: User, target: User) -> bool:
    """
    检查 user 是否可以管理 target。
    规则: super_admin 可管理所有人, admin 不可管理 super_admin,
          不可管理自己, 普通用户不可管理他人。
    """
    if user.id == target.id:
        return False  # 不可管理自己
    if user.role == ROLE_SUPER_ADMIN:
        return True
    if user.role == ROLE_ADMIN and target.role != ROLE_SUPER_ADMIN:
        return True
    return False


def change_user_role(
    actor: User,
    target: User,
    new_role: str,
) -> User:
    """
    兵部工具 · 角色变更
    ------------------
    由具备权限的管理员执行角色变更。
    礼部审核 → 刑部追踪 → 吏部记忆 → 北镇抚司监察。
    """
    from models.user import ROLES

    if new_role not in ROLES:
        raise ValueError(f"无效角色: {new_role}，有效角色: {ROLES}")

    # ── 礼部策略审核 ──
    # super_admin 只能由数据库设定，API 不可设置
    if new_role == ROLE_SUPER_ADMIN and actor.role != ROLE_SUPER_ADMIN:
        _notify_beizhenfusi(
            "change_role:super_admin_attempt",
            {"actor": actor.username, "actor_role": actor.role,
             "target": target.username, "new_role": new_role, "result": "blocked"}
        )
        raise PermissionError("只有超级管理员才能设置超级管理员角色")

    # 自己不可改自己角色
    if actor.id == target.id:
        raise ValueError("不可修改自己的角色")

    # 检查管理权限
    if not check_can_manage(actor, target):
        _notify_beizhenfusi(
            "change_role:permission_denied",
            {"actor": actor.username, "actor_role": actor.role,
             "target": target.username, "new_role": new_role, "result": "denied"}
        )
        raise PermissionError(
            f"{actor.username}({actor.role}) 无权管理 {target.username}({target.role})"
        )

    old_role = target.role

    # 礼部审核：降级操作需要黄区记录
    if ROLE_HIERARCHY.get(new_role, 0) < ROLE_HIERARCHY.get(old_role, 0):
        _notify_beizhenfusi(
            "change_role:demotion",
            {"actor": actor.username, "target": target.username,
             "old_role": old_role, "new_role": new_role, "result": "logged"}
        )

    # ── 执行变更 ──
    target.role = new_role

    # ── 刑部追踪 ──
    _trace_role_change(actor, target, old_role, new_role)

    # ── 吏部记忆 ──
    _record_role_change(actor, target, old_role, new_role)

    # ── 北镇抚司 ──
    _notify_beizhenfusi(
        "change_role:executed",
        {"actor": actor.username, "target": target.username,
         "old_role": old_role, "new_role": new_role, "result": "ok"}
    )

    return target
