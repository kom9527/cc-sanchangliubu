"""
用户模型 — 用户管理的核心数据定义
角色系统: user(普通) < admin(管理员) < super_admin(超级管理员)
"""

from datetime import datetime, timezone
from sqlalchemy import String, Boolean, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base

# ── 角色常量 ──────────────────────────────────────────────────
ROLE_USER = "user"
ROLE_ADMIN = "admin"
ROLE_SUPER_ADMIN = "super_admin"

ROLES = [ROLE_USER, ROLE_ADMIN, ROLE_SUPER_ADMIN]

ROLE_HIERARCHY = {
    ROLE_USER: 0,
    ROLE_ADMIN: 1,
    ROLE_SUPER_ADMIN: 2,
}


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    nickname: Mapped[str | None] = mapped_column(String(50), nullable=True, default=None)
    hashed_password: Mapped[str] = mapped_column(String(256), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    role: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ROLE_USER, index=True,
        comment="user | admin | super_admin"
    )
    export_locked_until: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    # ── 向后兼容属性 ──────────────────────────────────────
    @property
    def is_admin(self) -> bool:
        """向后兼容：admin 或 super_admin 均视为管理员"""
        return self.role in (ROLE_ADMIN, ROLE_SUPER_ADMIN)

    @is_admin.setter
    def is_admin(self, value: bool):
        """设置角色：True→admin, False→user (保留已有 super_admin)"""
        if self.role == ROLE_SUPER_ADMIN:
            return  # 不降级超级管理员
        self.role = ROLE_ADMIN if value else ROLE_USER

    # ── 角色判断 ──────────────────────────────────────────
    def has_role(self, required_role: str) -> bool:
        """检查用户是否满足角色要求（含层级）"""
        user_level = ROLE_HIERARCHY.get(self.role, 0)
        required_level = ROLE_HIERARCHY.get(required_role, 0)
        return user_level >= required_level

    @property
    def is_super_admin(self) -> bool:
        return self.role == ROLE_SUPER_ADMIN

    def __repr__(self) -> str:
        return f"<User(id={self.id}, username='{self.username}', role='{self.role}')>"
