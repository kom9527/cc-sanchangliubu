#!/usr/bin/env python3
"""
审计日志清理脚本
删除超过 90 天的审计日志。在虚拟环境中手动执行：
    source venv/bin/activate && python scripts/cleanup_audit_logs.py
"""

import sys
import os

# 将项目根目录加入路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from config import DATABASE_URL
from services.audit_service import cleanup_old_logs, count_logs

DAYS_TO_KEEP = 90


def main():
    print(f"🧹 审计日志清理脚本")
    print(f"   保留天数: {DAYS_TO_KEEP}")
    print(f"   数据库: {DATABASE_URL}")

    engine = create_engine(DATABASE_URL, echo=False)
    session = Session(engine)

    try:
        before = count_logs(session)
        print(f"   清理前日志数: {before}")

        removed = cleanup_old_logs(session, days=DAYS_TO_KEEP)
        after = count_logs(session)
        print(f"   已删除: {removed}")
        print(f"   清理后日志数: {after}")
        print("✅ 清理完成")
    except Exception as e:
        print(f"❌ 清理失败: {e}")
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
