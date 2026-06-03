"""
户部 · Token 追踪核心
----------------------
基于 tiktoken + SQLite，记录每次 API 调用的 Token 消耗与费用。
提供查询接口与 80% 预算预警。
"""

import sqlite3
import os
import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

import tiktoken

from config import MODEL_PRICING, MONTHLY_BUDGET_USD, WARNING_THRESHOLD, CRITICAL_THRESHOLD, DB_PATH

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ministry-of-revenue")


# ── 数据库初始化 ──────────────────────────────────────────

def init_db():
    """初始化 SQLite 数据库表。"""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS token_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            model TEXT NOT NULL,
            tokens_in INTEGER NOT NULL DEFAULT 0,
            tokens_out INTEGER NOT NULL DEFAULT 0,
            cost_usd REAL NOT NULL DEFAULT 0.0,
            task_label TEXT,
            recorded_at TEXT NOT NULL,
            metadata TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS budget_config (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            monthly_budget_usd REAL NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    # 初始化默认预算
    conn.execute("""
        INSERT OR IGNORE INTO budget_config (id, monthly_budget_usd, updated_at)
        VALUES (1, ?, ?)
    """, (MONTHLY_BUDGET_USD, datetime.now(timezone.utc).isoformat()))
    conn.commit()
    conn.close()
    logger.info(f"国库数据库就绪: {DB_PATH}")


# ── 定价与计算 ────────────────────────────────────────────

def estimate_tokens(text: str, model: str = "gpt-4o") -> int:
    """使用 tiktoken 估算文本的 Token 数。"""
    try:
        enc = tiktoken.encoding_for_model(model)
    except KeyError:
        enc = tiktoken.get_encoding("cl100k_base")
    return len(enc.encode(text))


def calculate_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    """根据模型定价计算费用（USD）。"""
    pricing = MODEL_PRICING.get(model, MODEL_PRICING["default"])
    cost = (tokens_in / 1_000_000) * pricing["input"] + \
           (tokens_out / 1_000_000) * pricing["output"]
    return round(cost, 6)


# ── 核心 API ──────────────────────────────────────────────

def record_usage(
    model: str,
    tokens_in: int,
    tokens_out: int,
    task_label: str = "",
    metadata: Optional[Dict[str, Any]] = None,
) -> int:
    """记录一次 API 调用。返回记录 ID。"""
    cost = calculate_cost(model, tokens_in, tokens_out)
    now = datetime.now(timezone.utc).isoformat()
    meta_json = __import__("json").dumps(metadata or {})

    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute(
        "INSERT INTO token_usage (model, tokens_in, tokens_out, cost_usd, task_label, recorded_at, metadata) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (model, tokens_in, tokens_out, cost, task_label, now, meta_json),
    )
    conn.commit()
    row_id = cur.lastrowid
    conn.close()

    logger.info(f"📊 [{model}] in={tokens_in} out={tokens_out} cost=${cost:.4f} | {task_label}")

    # 记录后自动检查预警
    _check_budget_alert()

    return row_id


def get_usage(
    model: Optional[str] = None,
    days: int = 30,
    task_label: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """查询 Token 使用记录。"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    query = "SELECT * FROM token_usage WHERE recorded_at >= date('now', ?)"
    params = [f"-{days} days"]

    if model:
        query += " AND model = ?"
        params.append(model)
    if task_label:
        query += " AND task_label = ?"
        params.append(task_label)

    query += " ORDER BY recorded_at DESC LIMIT 500"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_summary(days: int = 30) -> Dict[str, Any]:
    """获取汇总统计。"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    rows = conn.execute(
        "SELECT model, SUM(tokens_in) as total_in, SUM(tokens_out) as total_out, "
        "SUM(cost_usd) as total_cost, COUNT(*) as calls "
        "FROM token_usage WHERE recorded_at >= date('now', ?) "
        "GROUP BY model ORDER BY total_cost DESC",
        (f"-{days} days",),
    ).fetchall()

    total_cost = sum(r["total_cost"] for r in rows)
    total_tokens = sum(r["total_in"] + r["total_out"] for r in rows)

    # 获取预算信息
    budget_row = conn.execute("SELECT monthly_budget_usd FROM budget_config WHERE id=1").fetchone()
    monthly_budget = budget_row["monthly_budget_usd"] if budget_row else MONTHLY_BUDGET_USD

    conn.close()

    return {
        "period_days": days,
        "total_cost_usd": round(total_cost, 4),
        "total_tokens": total_tokens,
        "total_calls": sum(r["calls"] for r in rows),
        "monthly_budget_usd": monthly_budget,
        "budget_used_pct": round(total_cost / monthly_budget * 100, 2) if monthly_budget else 0,
        "by_model": [dict(r) for r in rows],
    }


def get_budget_status() -> Dict[str, Any]:
    """获取预算状态（含预警等级）。"""
    summary = get_summary(days=30)
    pct = summary["budget_used_pct"]

    if pct >= CRITICAL_THRESHOLD * 100:
        alert = "🔴 CRITICAL"
        msg = f"国库告急！已消耗 {pct:.1f}%（死线 {CRITICAL_THRESHOLD*100:.0f}%）"
    elif pct >= WARNING_THRESHOLD * 100:
        alert = "🟡 WARNING"
        msg = f"国库预警：已消耗 {pct:.1f}%（预警线 {WARNING_THRESHOLD*100:.0f}%）"
    else:
        alert = "🟢 OK"
        msg = f"国库充裕：已消耗 {pct:.1f}%"

    return {
        **summary,
        "alert_level": alert,
        "alert_message": msg,
        "warning_threshold_pct": WARNING_THRESHOLD * 100,
        "critical_threshold_pct": CRITICAL_THRESHOLD * 100,
    }


def update_budget(new_budget_usd: float) -> None:
    """更新月度预算。"""
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "UPDATE budget_config SET monthly_budget_usd = ?, updated_at = ? WHERE id = 1",
        (new_budget_usd, datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()
    conn.close()
    logger.info(f"月度预算已更新: ${new_budget_usd:.2f}")


def _check_budget_alert() -> Optional[str]:
    """内部预警检查。返回预警消息或 None。"""
    status = get_budget_status()
    if status["alert_level"] != "🟢 OK":
        logger.warning(status["alert_message"])
        return status["alert_message"]
    return None


# ── 初始化 ────────────────────────────────────────────────

init_db()
