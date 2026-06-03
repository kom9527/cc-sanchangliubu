"""
频率限制服务 — 数据导出防滥用
规则：同一用户 10 分钟内超 5 次请求 → 锁定 1 小时
"""

from datetime import datetime, UTC, timedelta
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from models.export_request import ExportRequest
from models.user import User

# 配置
EXPORT_WINDOW_MINUTES = 10
EXPORT_MAX_REQUESTS = 5
EXPORT_LOCK_HOURS = 1


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _is_locked(db: Session, user_id: int) -> bool:
    """检查用户是否处于导出锁定状态"""
    user = db.execute(select(User).where(User.id == user_id)).scalars().first()
    if not user:
        return False
    if user.export_locked_until is None:
        return False
    # 处理时区差异
    locked = user.export_locked_until
    if locked.tzinfo is not None:
        locked = locked.replace(tzinfo=None)
    if locked > _utcnow():
        return True
    # 锁定已过期，清除
    user.export_locked_until = None
    db.commit()
    return False


def _count_recent_requests(db: Session, user_id: int) -> int:
    """统计用户最近窗口期内的导出请求次数"""
    since = _utcnow() - timedelta(minutes=EXPORT_WINDOW_MINUTES)
    return db.execute(
        select(func.count()).select_from(ExportRequest).where(
            ExportRequest.user_id == user_id,
            ExportRequest.requested_at >= since,
        )
    ).scalar() or 0


def check_and_record_export_request(db: Session, user_id: int) -> tuple[bool, str]:
    """
    检查是否允许导出请求，记录本次请求。
    返回 (allowed: bool, reason: str)
    """
    # 1. 检查是否已被锁定
    if _is_locked(db, user_id):
        user = db.execute(select(User).where(User.id == user_id)).scalars().first()
        locked_until = user.export_locked_until
        if locked_until and locked_until.tzinfo is not None:
            locked_until = locked_until.replace(tzinfo=None)
        return False, f"导出功能已锁定至 {locked_until.strftime('%H:%M:%S')}，请稍后再试"

    # 2. 统计最近请求数
    recent_count = _count_recent_requests(db, user_id)

    # 3. 记录本次请求
    req = ExportRequest(user_id=user_id, action="export")
    db.add(req)
    db.commit()

    # 4. 判断是否触发锁定
    if recent_count >= EXPORT_MAX_REQUESTS:
        user = db.execute(select(User).where(User.id == user_id)).scalars().first()
        lock_until = _utcnow() + timedelta(hours=EXPORT_LOCK_HOURS)
        user.export_locked_until = lock_until
        db.commit()
        return False, f"10 分钟内请求超过 {EXPORT_MAX_REQUESTS} 次，导出功能已锁定 1 小时"

    return True, "允许"


def cleanup_old_requests(db: Session) -> int:
    """清理超过窗口期 2 倍的旧记录，返回清理数量"""
    cutoff = _utcnow() - timedelta(minutes=EXPORT_WINDOW_MINUTES * 2)
    old = db.execute(
        select(ExportRequest).where(ExportRequest.requested_at < cutoff)
    ).scalars().all()
    count = len(old)
    for r in old:
        db.delete(r)
    db.commit()
    return count
