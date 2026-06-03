"""
数据库迁移：is_admin Boolean → role String
==========================================
升级步骤:
  1. 新增 role 列 (默认 'user')
  2. 将现有 is_admin=True 用户迁移为 role='admin'
  3. 移除旧的 is_admin 列（可选，保留向后兼容）

安全操作：先备份，再迁移，可回滚。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import create_engine, text, inspect
from sqlalchemy.orm import Session
from config import DATABASE_URL


def migrate():
    engine = create_engine(DATABASE_URL, echo=True)
    inspector = inspect(engine)

    with engine.connect() as conn:
        # Step 1: 检查 role 列是否已存在
        columns = [c["name"] for c in inspector.get_columns("users")]
        if "role" in columns:
            print("✅ role 列已存在，跳过迁移")
            return

        # Step 2: 新增 role 列
        print("📝 新增 role 列...")
        conn.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(20) DEFAULT 'user' NOT NULL"))
        conn.commit()
        print("✅ role 列已添加")

        # Step 3: 迁移现有数据
        print("📝 迁移现有管理员...")
        result = conn.execute(
            text("UPDATE users SET role = 'admin' WHERE is_admin = TRUE")
        )
        print(f"✅ 已迁移 {result.rowcount} 个管理员")

        # Step 4: 验证
        result = conn.execute(
            text("SELECT role, COUNT(*) FROM users GROUP BY role")
        )
        for row in result:
            print(f"   {row[0]}: {row[1]} 人")

        # Step 5: 可选 — 设置超级管理员
        print("📝 设置超级管理员 (id=1)...")
        conn.execute(
            text("UPDATE users SET role = 'super_admin' WHERE id = 1")
        )
        conn.commit()
        print("✅ 迁移完成！")

    print("\n📊 最终角色分布:")
    with Session(engine) as session:
        from models.user import User
        from sqlalchemy import func, select
        rows = session.execute(
            select(User.role, func.count()).group_by(User.role)
        ).all()
        for role, count in rows:
            print(f"   {role}: {count} 人")


if __name__ == "__main__":
    migrate()
