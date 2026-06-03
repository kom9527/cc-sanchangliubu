"""
标签系统 · 数据模型
==================
Tag: 标签（名称唯一，最长20字符）
MemoTag: 备忘录-标签关联（多对多）
"""

from datetime import datetime, timezone, UTC
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from .base import Base


def _naive_utc():
    """生成 naive UTC datetime（兼容 SQLite 与 PostgreSQL）。"""
    return datetime.now(UTC).replace(tzinfo=None)


class Tag(Base):
    """标签 — 可跨备忘录复用。"""
    __tablename__ = "tags"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(20), nullable=False, unique=True, index=True)
    created_at = Column(DateTime, nullable=False, default=_naive_utc)

    # 关联
    memo_links = relationship("MemoTag", back_populates="tag", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Tag id={self.id} name='{self.name}'>"


class MemoTag(Base):
    """备忘录-标签关联（多对多联结表）。"""
    __tablename__ = "memo_tags"
    __table_args__ = (
        UniqueConstraint("memo_id", "tag_id", name="uq_memo_tag"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    memo_id = Column(Integer, ForeignKey("memos.id", ondelete="CASCADE"), nullable=False, index=True)
    tag_id = Column(Integer, ForeignKey("tags.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=_naive_utc)

    # 关联
    tag = relationship("Tag", back_populates="memo_links")
    memo = relationship("Memo", back_populates="tag_links")

    def __repr__(self):
        return f"<MemoTag memo_id={self.memo_id} tag_id={self.tag_id}>"
