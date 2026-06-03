"""
标签系统 · 迁移脚本
==================
创建 tags 表与 memo_tags 联结表。
运行方式: python migration_tag.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import create_engine
from config import DATABASE_URL

# PostgreSQL engine (not SQLite — real migration)
engine = create_engine(DATABASE_URL, echo=False)

from models.base import Base
from models.tag import Tag, MemoTag  # noqa: F401 — 触发表注册


def migrate():
    """执行迁移：创建不存在的表。"""
    print("🏷️  标签系统迁移 (PostgreSQL)")
    print("=" * 40)

    # 创建新表
    Base.metadata.create_all(engine, tables=[
        Base.metadata.tables["tags"],
        Base.metadata.tables["memo_tags"],
    ])
    print("✅ tags 表已创建")
    print("✅ memo_tags 表已创建")

    # 验证
    with engine.connect() as conn:
        result = conn.execute(engine.dialect.get_table_names(conn))
        tables = list(result)
        print(f"  当前数据库表: {tables}")


if __name__ == "__main__":
    migrate()
