"""
认证系统 — 密码哈希、用户注册、登录验证
"""

import bcrypt
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import BCRYPT_ROUNDS
from models.user import User
from services.audit_service import record_log
from models.audit_log import ACTION_LOGIN
from auth.jwt_handler import create_access_token


def hash_password(password: str) -> str:
    """对明文密码进行 bcrypt 哈希"""
    salt = bcrypt.gensalt(rounds=BCRYPT_ROUNDS)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证密码是否匹配"""
    return bcrypt.checkpw(
        plain_password.encode("utf-8"),
        hashed_password.encode("utf-8"),
    )


def register_user(
    db: Session,
    username: str,
    email: str,
    password: str,
    is_admin: bool = False,
    role: str | None = None,
) -> User:
    """注册新用户，返回创建的 User 对象。
    默认角色为 user，超级管理员只能由数据库直接设定。
    """
    from models.user import ROLE_USER, ROLE_ADMIN, ROLE_SUPER_ADMIN

    # 检查用户名和邮箱是否已存在
    existing = db.execute(
        select(User).where(
            (User.username == username) | (User.email == email)
        )
    ).scalars().first()

    if existing:
        if existing.username == username:
            raise ValueError(f"用户名 '{username}' 已被占用")
        raise ValueError(f"邮箱 '{email}' 已被注册")

    # 确定角色：role 参数优先，否则兼容 is_admin
    if role and role in (ROLE_USER, ROLE_ADMIN):
        final_role = role
    elif is_admin:
        final_role = ROLE_ADMIN
    else:
        final_role = ROLE_USER

    # 禁止通过 API 注册 super_admin
    if role == ROLE_SUPER_ADMIN:
        raise ValueError("超级管理员只能由数据库直接设定")

    user = User(
        username=username,
        email=email,
        hashed_password=hash_password(password),
        role=final_role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def login_user(db: Session, username: str, password: str) -> dict | None:
    """验证用户登录，成功返回带 token 的字典，失败返回 None"""
    user = db.execute(
        select(User).where(User.username == username)
    ).scalars().first()

    if not user or not user.is_active:
        return None

    if not verify_password(password, user.hashed_password):
        return None

    token = create_access_token(user.id, user.username)
    record_log(db, user.id, ACTION_LOGIN, ip_address="127.0.0.1")
    return {
        "access_token": token,
        "user_id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "is_admin": user.is_admin,  # 向后兼容
    }


def get_current_user(db: Session, token: str) -> User | None:
    """根据 JWT 令牌获取当前用户"""
    from auth.jwt_handler import decode_access_token

    payload = decode_access_token(token)
    if not payload:
        return None

    user_id = payload.get("sub")
    if not user_id:
        return None

    return db.execute(
        select(User).where(User.id == int(user_id))
    ).scalars().first()
