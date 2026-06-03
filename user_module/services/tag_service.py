"""
标签系统 · 业务逻辑
==================
CRUD + 筛选 + 统计
"""

import logging
from typing import List, Optional, Dict, Any
from datetime import datetime, UTC

from sqlalchemy import func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from models.tag import Tag, MemoTag
from models.memo import Memo

logger = logging.getLogger("tag_service")


class TagService:
    """标签服务 — 标签 CRUD + 备忘录关联。"""

    def __init__(self, db: Session):
        self.db = db

    # ── 标签 CRUD ──────────────────────────────────────────

    def create_tag(self, name: str) -> Dict[str, Any]:
        """创建标签。name 自动 trim，最长 20 字符。"""
        name = name.strip()[:20]
        if not name:
            raise ValueError("标签名不能为空")

        existing = self.db.query(Tag).filter(Tag.name == name).first()
        if existing:
            return {"status": "exists", "tag": self._tag_dict(existing)}

        tag = Tag(name=name)
        self.db.add(tag)
        self.db.commit()
        self.db.refresh(tag)
        logger.info(f"标签已创建: '{name}' (id={tag.id})")
        return {"status": "created", "tag": self._tag_dict(tag)}

    def list_tags(self) -> List[Dict[str, Any]]:
        """列出所有标签，按创建时间排序。"""
        tags = self.db.query(Tag).order_by(Tag.created_at).all()
        return [self._tag_dict(t) for t in tags]

    def get_tag(self, tag_id: int) -> Optional[Dict[str, Any]]:
        """获取单个标签。"""
        tag = self.db.query(Tag).filter(Tag.id == tag_id).first()
        return self._tag_dict(tag) if tag else None

    def get_tag_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """按名称查找标签。"""
        tag = self.db.query(Tag).filter(Tag.name == name.strip()).first()
        return self._tag_dict(tag) if tag else None

    def delete_tag(self, tag_id: int) -> bool:
        """删除标签及所有关联。"""
        tag = self.db.query(Tag).filter(Tag.id == tag_id).first()
        if not tag:
            return False
        name = tag.name
        self.db.delete(tag)
        self.db.commit()
        logger.info(f"标签已删除: '{name}' (id={tag_id})")
        return True

    # ── 备忘录-标签关联 ────────────────────────────────────

    def add_tag_to_memo(self, memo_id: int, tag_id: int) -> Dict[str, Any]:
        """为备忘录添加标签。"""
        tag = self.db.query(Tag).filter(Tag.id == tag_id).first()
        if not tag:
            raise ValueError(f"标签不存在: {tag_id}")
        memo = self.db.query(Memo).filter(Memo.id == memo_id).first()
        if not memo:
            raise ValueError(f"备忘录不存在: {memo_id}")

        existing = (
            self.db.query(MemoTag)
            .filter(MemoTag.memo_id == memo_id, MemoTag.tag_id == tag_id)
            .first()
        )
        if existing:
            return {"status": "already_linked", "memo_id": memo_id, "tag_id": tag_id}

        link = MemoTag(memo_id=memo_id, tag_id=tag_id)
        self.db.add(link)
        self.db.commit()
        logger.info(f"标签关联: memo#{memo_id} ← tag#{tag_id} ('{tag.name}')")
        return {"status": "linked", "memo_id": memo_id, "tag_id": tag_id, "tag_name": tag.name}

    def remove_tag_from_memo(self, memo_id: int, tag_id: int) -> bool:
        """移除备忘录的标签。"""
        link = (
            self.db.query(MemoTag)
            .filter(MemoTag.memo_id == memo_id, MemoTag.tag_id == tag_id)
            .first()
        )
        if not link:
            return False
        self.db.delete(link)
        self.db.commit()
        return True

    # ── 筛选与统计 ─────────────────────────────────────────

    def get_memos_by_tag(self, tag_id: int, limit: int = 100) -> List[Dict[str, Any]]:
        """按标签筛选备忘录。"""
        tag = self.db.query(Tag).filter(Tag.id == tag_id).first()
        if not tag:
            return []
        memos = (
            self.db.query(Memo)
            .join(MemoTag, MemoTag.memo_id == Memo.id)
            .filter(MemoTag.tag_id == tag_id)
            .order_by(Memo.created_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": m.id,
                "title": m.title,
                "content": m.content[:200] if m.content else "",
                "user_id": m.user_id,
                "created_at": m.created_at.isoformat() if m.created_at else None,
                "tags": self.get_tags_for_memo(m.id),
            }
            for m in memos
        ]

    def get_tags_for_memo(self, memo_id: int) -> List[Dict[str, Any]]:
        """获取备忘录的所有标签。"""
        tags = (
            self.db.query(Tag)
            .join(MemoTag, MemoTag.tag_id == Tag.id)
            .filter(MemoTag.memo_id == memo_id)
            .all()
        )
        return [self._tag_dict(t) for t in tags]

    def count_memos_by_tag(self) -> List[Dict[str, Any]]:
        """按标签统计备忘录数量。"""
        results = (
            self.db.query(Tag.name, func.count(MemoTag.memo_id))
            .outerjoin(MemoTag, MemoTag.tag_id == Tag.id)
            .group_by(Tag.id, Tag.name)
            .order_by(func.count(MemoTag.memo_id).desc())
            .all()
        )
        return [{"tag_name": name, "memo_count": count} for name, count in results]

    def tag_stats(self) -> Dict[str, Any]:
        """标签系统全局统计。"""
        total_tags = self.db.query(func.count(Tag.id)).scalar()
        total_links = self.db.query(func.count(MemoTag.id)).scalar()
        return {
            "total_tags": total_tags,
            "total_links": total_links,
            "by_tag": self.count_memos_by_tag(),
        }

    # ── 内部工具 ───────────────────────────────────────────

    def _tag_dict(self, tag: Tag) -> Dict[str, Any]:
        return {
            "id": tag.id,
            "name": tag.name,
            "created_at": tag.created_at.isoformat() if tag.created_at else None,
        }
