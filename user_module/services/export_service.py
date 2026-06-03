"""
数据导出服务
流程：验证用户 → 频率检查 → 生成一次性令牌 → 凭令牌导出 JSON
"""

import os
import base64
import json
from datetime import datetime, UTC, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.user import User
from services.audit_service import record_log
from models.audit_log import ACTION_EXPORT_DATA
from models.memo import Memo
from models.export_token import ExportToken
from services.rate_limiter import check_and_record_export_request
from services.memo_service import get_memos_by_user


def _generate_export_token_str() -> str:
    """生成 Base32 编码的随机导出令牌（32 字节 = 52 字符）"""
    return base64.b32encode(os.urandom(32)).decode("utf-8").rstrip("=")


def request_export(db: Session, user_id: int) -> dict:
    """
    请求数据导出。
    返回 {"success": bool, "token": str|None, "error": str|None}
    """
    # 1. 验证用户存在
    user = db.execute(select(User).where(User.id == user_id)).scalars().first()
    if not user:
        return {"success": False, "token": None, "error": "用户不存在"}

    # 2. 频率检查
    allowed, reason = check_and_record_export_request(db, user_id)
    if not allowed:
        return {"success": False, "token": None, "error": reason}

    # 3. 作废旧令牌
    old_tokens = db.execute(
        select(ExportToken).where(
            ExportToken.user_id == user_id,
            ExportToken.is_used == False,  # noqa: E712
        )
    ).scalars().all()
    for t in old_tokens:
        t.is_used = True

    # 4. 生成新令牌
    export_token = ExportToken(
        token=_generate_export_token_str(),
        user_id=user_id,
    )
    db.add(export_token)
    db.commit()
    db.refresh(export_token)

    return {
        "success": True,
        "token": export_token.token,
        "error": None,
    }


def execute_export(db: Session, token: str) -> dict:
    """
    凭令牌执行数据导出。
    返回 {"success": bool, "data": list|None, "error": str|None}
    令牌验证通过后立即标记为已使用（一次性）。
    """
    # 1. 查找令牌
    export_token = db.execute(
        select(ExportToken).where(ExportToken.token == token)
    ).scalars().first()

    if not export_token:
        return {"success": False, "data": None, "error": "无效的下载令牌"}

    if not export_token.is_valid:
        if export_token.is_used:
            return {"success": False, "data": None, "error": "此下载链接已被使用"}
        if export_token.is_expired:
            return {"success": False, "data": None, "error": "下载链接已过期（5 分钟有效）"}

    # 2. 标记已使用（一次性）
    export_token.is_used = True

    # 3. 导出数据
    memos = get_memos_by_user(db, export_token.user_id)
    user = db.execute(select(User).where(User.id == export_token.user_id)).scalars().first()

    data = {
        "exported_at": datetime.now(UTC).replace(tzinfo=None).isoformat() + "Z",
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
        },
        "total_memos": len(memos),
        "memos": [m.to_dict() for m in memos],
    }

    db.commit()
    record_log(db, user.id, ACTION_EXPORT_DATA, ip_address="127.0.0.1")
    return {"success": True, "data": data, "error": None}
