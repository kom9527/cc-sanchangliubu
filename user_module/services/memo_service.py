"""
备忘录服务 — CRUD + 种子数据
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.memo import Memo
from services.audit_service import record_log
from models.audit_log import ACTION_CREATE_MEMO, ACTION_UPDATE_MEMO, ACTION_DELETE_MEMO


def create_memo(db: Session, user_id: int, title: str, content: str = "") -> Memo:
    """创建备忘录"""
    memo = Memo(user_id=user_id, title=title, content=content)
    db.add(memo)
    db.commit()
    db.refresh(memo)
    record_log(db, user_id, ACTION_CREATE_MEMO, target_id=memo.id, target_type="memo")
    return memo


def get_memos_by_user(db: Session, user_id: int) -> list[Memo]:
    """获取用户的所有备忘录"""
    return list(
        db.execute(
            select(Memo)
            .where(Memo.user_id == user_id)
            .order_by(Memo.created_at.asc())
        ).scalars().all()
    )


def get_memo_by_id(db: Session, memo_id: int) -> Memo | None:
    """按 ID 获取备忘录"""
    return db.execute(select(Memo).where(Memo.id == memo_id)).scalars().first()


def update_memo(db: Session, memo_id: int, *, title: str | None = None, content: str | None = None) -> Memo | None:
    """更新备忘录"""
    memo = get_memo_by_id(db, memo_id)
    if not memo:
        return None
    if title is not None:
        memo.title = title
    if content is not None:
        memo.content = content
    db.commit()
    db.refresh(memo)
    record_log(db, memo.user_id, ACTION_UPDATE_MEMO, target_id=memo.id, target_type="memo")
    return memo


def delete_memo(db: Session, memo_id: int) -> bool:
    """删除备忘录"""
    memo = get_memo_by_id(db, memo_id)
    if not memo:
        return False
    user_id = memo.user_id
    db.delete(memo)
    db.commit()
    record_log(db, user_id, ACTION_DELETE_MEMO, target_id=memo_id, target_type="memo")
    return True


def seed_demo_memos(db: Session, user_id: int) -> list[Memo]:
    """为指定用户生成演示备忘录（用于测试导出功能）"""
    demos = [
        {"title": "隆中对纪要", "content": "自董卓已来，豪杰并起……若跨有荆、益，保其岩阻，西和诸戎，南抚夷越，外结好孙权，内修政理。"},
        {"title": "出师表", "content": "臣亮言：先帝创业未半而中道崩殂，今天下三分，益州疲弊，此诚危急存亡之秋也。"},
        {"title": "诫子书", "content": "夫君子之行，静以修身，俭以养德。非淡泊无以明志，非宁静无以致远。"},
        {"title": "八阵图笔记", "content": "天覆阵、地载阵、风扬阵、云垂阵、龙飞阵、虎翼阵、鸟翔阵、蛇蟠阵。八阵相连，变化无穷。"},
        {"title": "木牛流马设计稿", "content": "木牛：方腹曲头，一脚四足。流马：肋长三尺五寸，广三寸，厚二寸二分。载一岁粮，日行二十里。"},
    ]
    memos = []
    for d in demos:
        memo = create_memo(db, user_id=user_id, title=d["title"], content=d["content"])
        memos.append(memo)
    return memos
