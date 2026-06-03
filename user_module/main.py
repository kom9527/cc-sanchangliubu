"""
智能备忘录 — 主入口
用户管理模块 + 认证系统 + 数据库连接
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from config import DATABASE_URL
from models.base import Base
from models.user import User  # noqa: F401 — 确保模型被注册
from auth.auth import register_user, login_user, get_current_user
from services.user_service import (
    get_user_by_id,
    list_users,
    update_user,
    delete_user,
    count_users,
)


def init_db() -> None:
    """初始化数据库 — 创建所有表"""
    engine = create_engine(DATABASE_URL, echo=False)
    Base.metadata.create_all(engine)
    print("✅ 数据库表已创建")


def get_session() -> Session:
    """获取数据库会话"""
    engine = create_engine(DATABASE_URL, echo=False)
    return Session(engine)


# ── 命令行演示入口 ──

def main():
    """命令行演示：注册、登录、查询用户"""
    init_db()
    session = get_session()

    try:
        # 1. 注册管理员
        print("\n📝 注册管理员用户...")
        admin = register_user(
            session,
            username="zhugeliang",
            email="zhugeliang@shu.han",
            password="LongzhongDui2024!",
            is_admin=True,
        )
        print(f"   ✅ 管理员已创建: {admin}")

        # 2. 注册普通用户
        print("\n📝 注册普通用户...")
        user = register_user(
            session,
            username="liubei",
            email="liubei@shu.han",
            password="ShuHan2024!",
        )
        print(f"   ✅ 用户已创建: {user}")

        # 3. 登录验证
        print("\n🔑 登录验证...")
        result = login_user(session, "zhugeliang", "LongzhongDui2024!")
        if result:
            print(f"   ✅ 登录成功: {result['username']} (id={result['user_id']})")
            print(f"   🔐 Token: {result['access_token'][:40]}...")

        # 4. 密码错误测试
        print("\n🔑 错误密码测试...")
        result = login_user(session, "zhugeliang", "wrong_password")
        print(f"   {'❌ 正确拒绝' if result is None else '⚠️ 异常：未拒绝'}")

        # 5. 查询用户
        print("\n🔍 查询用户列表...")
        users = list_users(session)
        for u in users:
            print(f"   - {u}")

        # 6. Token 验证
        print("\n🛡️ Token 验证...")
        token = login_user(session, "zhugeliang", "LongzhongDui2024!")["access_token"]
        current = get_current_user(session, token)
        print(f"   ✅ 当前用户: {current}")

        # 7. 统计
        print(f"\n📊 总用户数: {count_users(session)}")

    except Exception as e:
        print(f"❌ 错误: {e}")
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
