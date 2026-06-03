"""
审计日志模型 — 记录所有用户操作
只允许 INSERT 和 SELECT，不暴露 UPDATE/DELETE API
"""

from datetime import datetime, UTC
from sqlalchemy import String, Integer, DateTime, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)

# 支持的操作类型
ACTION_LOGIN = "login"
ACTION_CREATE_MEMO = "create_memo"
ACTION_UPDATE_MEMO = "update_memo"
ACTION_DELETE_MEMO = "delete_memo"
ACTION_EXPORT_DATA = "export_data"
ACTION_UPDATE_NICKNAME = "update_nickname"


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True
    )
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ip_address: Mapped[str] = mapped_column(
        String(45), nullable=False, default="127.0.0.1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, server_default=func.now(), index=True
    )

    # 复合索引：加速按时间+类型筛选
    __table_args__ = (
        Index("idx_audit_created_action", "created_at", "action"),
        Index("idx_audit_user_created", "user_id", "created_at"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "action": self.action,
            "target_id": self.target_id,
            "target_type": self.target_type,
            "ip_address": self.ip_address,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:
        return f"<AuditLog(id={self.id}, user={self.user_id}, action='{self.action}')>"
