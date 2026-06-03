"""
密码重置令牌模型
令牌使用 Base32 编码，15 分钟过期，一次性使用
"""

from datetime import datetime, timedelta, UTC
from sqlalchemy import String, Boolean, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base


def _utcnow() -> datetime:
    """返回当前 UTC 时间（naive，兼容 SQLite 不保存时区信息）"""
    return datetime.now(UTC).replace(tzinfo=None)


class ResetToken(Base):
    __tablename__ = "reset_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    token: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    is_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=_utcnow,
        server_default=func.now(),
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: _utcnow() + timedelta(minutes=15),
    )

    @property
    def is_expired(self) -> bool:
        """检查令牌是否过期。处理 SQLite/PostgreSQL 时区差异。"""
        now = datetime.now(UTC).replace(tzinfo=None)
        expires = self.expires_at
        if expires.tzinfo is not None:
            expires = expires.replace(tzinfo=None)
        return now > expires

    @property
    def is_valid(self) -> bool:
        return not self.is_used and not self.is_expired

    def __repr__(self) -> str:
        try:
            return f"<ResetToken(id={self.id}, user_id={self.user_id}, valid={self.is_valid})>"
        except Exception:
            return f"<ResetToken(id={self.id})>"
