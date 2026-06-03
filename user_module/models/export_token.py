"""
数据导出令牌模型
一次性使用，5 分钟过期，Base32 编码
"""

from datetime import datetime, UTC, timedelta
from sqlalchemy import String, Boolean, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class ExportToken(Base):
    __tablename__ = "export_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    token: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    is_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: _utcnow() + timedelta(minutes=5)
    )

    @property
    def is_expired(self) -> bool:
        now = _utcnow()
        expires = self.expires_at
        if expires.tzinfo is not None:
            expires = expires.replace(tzinfo=None)
        return now > expires

    @property
    def is_valid(self) -> bool:
        return not self.is_used and not self.is_expired

    def __repr__(self) -> str:
        try:
            return f"<ExportToken(id={self.id}, user_id={self.user_id}, valid={self.is_valid})>"
        except Exception:
            return f"<ExportToken(id={self.id})>"
