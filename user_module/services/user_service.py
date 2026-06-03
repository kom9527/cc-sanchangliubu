"""
用户管理服务 — CRUD + 角色管理
六部协同：吏部记忆 · 户部计量 · 礼部审核 · 刑部追踪 · 兵部校验 · 工部装饰器
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.user import User, ROLE_USER, ROLE_ADMIN, ROLE_SUPER_ADMIN
from auth.auth import hash_password
from auth.permissions import check_can_manage, change_user_role, require_role
from services.audit_service import record_log
from models.audit_log import ACTION_UPDATE_NICKNAME


def get_user_by_id(db: Session, user_id: int) -> User | None:
    """按 ID 获取用户"""
    return db.execute(select(User).where(User.id == user_id)).scalars().first()


def get_user_by_username(db: Session, username: str) -> User | None:
    """按用户名获取用户"""
    return db.execute(
        select(User).where(User.username == username)
    ).scalars().first()


def list_users(db: Session, skip: int = 0, limit: int = 100) -> list[User]:
    """分页列出用户"""
    return list(
        db.execute(select(User).offset(skip).limit(limit)).scalars().all()
    )


def update_user(
    db: Session,
    user_id: int,
    *,
    email: str | None = None,
    password: str | None = None,
    is_active: bool | None = None,
    role: str | None = None,
    actor: User | None = None,
) -> User | None:
    """更新用户信息。actor 参数用于角色变更的权限校验。"""
    user = get_user_by_id(db, user_id)
    if not user:
        return None

    if email is not None:
        # 检查邮箱唯一性
        existing = db.execute(
            select(User).where(User.email == email, User.id != user_id)
        ).scalars().first()
        if existing:
            raise ValueError(f"邮箱 '{email}' 已被其他用户使用")
        user.email = email

    if password is not None:
        user.hashed_password = hash_password(password)

    if is_active is not None:
        user.is_active = is_active

    if role is not None:
        # ── 礼部审核 + 刑部追踪 + 吏部记忆 + 北镇抚司监察 ──
        if actor is None:
            raise PermissionError("角色变更需要提供操作者 (actor)")
        change_user_role(actor, user, role)

    db.commit()
    db.refresh(user)
    return user


def update_nickname(
    db: Session,
    user_id: int,
    new_nickname: str,
    *,
    actor_id: int,
) -> User:
    """更新用户昵称。

    actor_id — 操作者 ID，用于审计日志记录。
    调用方须确保 actor_id 为本人或管理员，否则不允执行。
    """
    # ── 校验 ──
    if not new_nickname or not new_nickname.strip():
        raise ValueError("昵称不能为空")
    if len(new_nickname) > 50:
        raise ValueError("昵称不能超过50字符")

    user = get_user_by_id(db, user_id)
    if not user:
        raise ValueError("用户不存在")

    user.nickname = new_nickname.strip()
    db.commit()
    db.refresh(user)

    # ── 审计埋点 ──
    record_log(
        db, actor_id,
        ACTION_UPDATE_NICKNAME,
        target_id=user_id, target_type="user",
    )
    return user


def delete_user(db: Session, user_id: int, *, actor: User) -> bool:
    """删除用户。需要管理员权限，不可删除 super_admin。"""
    user = get_user_by_id(db, user_id)
    if not user:
        return False

    # 权限检查
    if user.role == ROLE_SUPER_ADMIN:
        raise PermissionError("不可删除超级管理员")
    if not check_can_manage(actor, user):
        raise PermissionError(f"{actor.username} 无权删除 {user.username}")

    db.delete(user)
    db.commit()
    return True


def count_users(db: Session) -> int:
    """统计用户总数"""
    from sqlalchemy import func
    return db.execute(select(func.count()).select_from(User)).scalar() or 0


def list_users_by_role(db: Session, role: str) -> list[User]:
    """按角色列出用户"""
    return list(
        db.execute(select(User).where(User.role == role)).scalars().all()
    )


def get_role_summary(db: Session) -> dict:
    """获取角色分布统计"""
    from sqlalchemy import func
    rows = db.execute(
        select(User.role, func.count()).group_by(User.role)
    ).all()
    return {role: count for role, count in rows}
