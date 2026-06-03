"""
密码重置服务
流程：用户请求重置 → 生成令牌 → 验证令牌 → 更新密码 → 标记令牌已用
"""

import os
import base64
from datetime import datetime, timedelta, UTC

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.user import User
from models.reset_token import ResetToken
from auth.auth import hash_password


def _generate_reset_token() -> str:
    """生成 Base32 编码的随机重置令牌（20 字节 = 32 字符）"""
    return base64.b32encode(os.urandom(20)).decode("utf-8").rstrip("=")


def request_password_reset(db: Session, email: str) -> str | None:
    """
    请求密码重置。
    - 邮箱存在 → 生成令牌并返回
    - 邮箱不存在 → 返回 None（不泄露用户信息）
    """
    user = db.execute(
        select(User).where(User.email == email)
    ).scalars().first()

    if not user:
        return None  # 不暴露用户是否存在

    # 作废该用户所有旧令牌
    db.execute(
        select(ResetToken).where(
            ResetToken.user_id == user.id,
            ResetToken.is_used == False,  # noqa: E712
        )
    )
    old_tokens = db.execute(
        select(ResetToken).where(
            ResetToken.user_id == user.id,
            ResetToken.is_used == False,  # noqa: E712
        )
    ).scalars().all()
    for t in old_tokens:
        t.is_used = True

    # 创建新令牌
    reset_token = ResetToken(
        token=_generate_reset_token(),
        user_id=user.id,
    )
    db.add(reset_token)
    db.commit()
    db.refresh(reset_token)
    return reset_token.token


def verify_reset_token(db: Session, token: str) -> int | None:
    """
    验证重置令牌是否有效。返回 user_id 或 None。
    """
    reset_token = db.execute(
        select(ResetToken).where(ResetToken.token == token)
    ).scalars().first()

    if not reset_token:
        return None
    if not reset_token.is_valid:
        return None

    return reset_token.user_id


def execute_password_reset(
    db: Session,
    token: str,
    new_password: str,
) -> bool:
    """
    执行密码重置。
    1. 验证令牌
    2. 更新密码
    3. 标记令牌已使用
    返回是否成功。
    """
    user_id = verify_reset_token(db, token)
    if user_id is None:
        return False

    user = db.execute(select(User).where(User.id == user_id)).scalars().first()
    if not user:
        return False

    # 更新密码
    user.hashed_password = hash_password(new_password)

    # 标记令牌已使用
    reset_token = db.execute(
        select(ResetToken).where(ResetToken.token == token)
    ).scalars().first()
    if reset_token:
        reset_token.is_used = True

    db.commit()
    return True


def cleanup_expired_tokens(db: Session) -> int:
    """清理过期令牌，返回清理数量"""
    expired = db.execute(
        select(ResetToken).where(ResetToken.expires_at < datetime.now(UTC).replace(tzinfo=None))
    ).scalars().all()
    count = len(expired)
    for t in expired:
        db.delete(t)
    db.commit()
    return count
