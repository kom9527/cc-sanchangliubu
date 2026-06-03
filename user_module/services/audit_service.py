"""
审计日志服务 — 记录 + 查询
查询接口仅限管理员调用
"""

from datetime import datetime, UTC, timedelta
from sqlalchemy import select, func, and_
from sqlalchemy.orm import Session

from models.audit_log import AuditLog


def record_log(
    db: Session,
    user_id: int,
    action: str,
    target_id: int | None = None,
    target_type: str | None = None,
    ip_address: str = "127.0.0.1",
) -> AuditLog:
    """记录一条审计日志"""
    log = AuditLog(
        user_id=user_id,
        action=action,
        target_id=target_id,
        target_type=target_type,
        ip_address=ip_address,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def query_logs(
    db: Session,
    *,
    user_id: int | None = None,
    action: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict:
    """
    管理员查询审计日志，支持多维度筛选 + 分页。
    返回 {"total": int, "page": int, "page_size": int, "logs": list[dict]}
    """
    conditions = []

    if user_id is not None:
        conditions.append(AuditLog.user_id == user_id)
    if action is not None:
        conditions.append(AuditLog.action == action)
    if since is not None:
        s = since
        if s.tzinfo is not None:
            s = s.replace(tzinfo=None)
        conditions.append(AuditLog.created_at >= s)
    if until is not None:
        u = until
        if u.tzinfo is not None:
            u = u.replace(tzinfo=None)
        conditions.append(AuditLog.created_at <= u)

    base_query = select(AuditLog)
    if conditions:
        base_query = base_query.where(and_(*conditions))

    # 总数
    count_query = select(func.count()).select_from(AuditLog)
    if conditions:
        count_query = count_query.where(and_(*conditions))
    total = db.execute(count_query).scalar() or 0

    # 分页
    offset = (page - 1) * page_size
    logs = list(
        db.execute(
            base_query.order_by(AuditLog.created_at.desc())
            .offset(offset)
            .limit(page_size)
        ).scalars().all()
    )

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "logs": [log.to_dict() for log in logs],
    }


def cleanup_old_logs(db: Session, days: int = 90) -> int:
    """清理超过指定天数的审计日志，返回清理数量"""
    cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)
    old_logs = db.execute(
        select(AuditLog).where(AuditLog.created_at < cutoff)
    ).scalars().all()
    count = len(old_logs)
    for log in old_logs:
        db.delete(log)
    db.commit()
    return count


def count_logs(db: Session) -> int:
    """统计日志总数"""
    return db.execute(
        select(func.count()).select_from(AuditLog)
    ).scalar() or 0
