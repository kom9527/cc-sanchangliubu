"""
礼部 · 配置
-----------
门下省安全策略配置。
"""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ── 操作风险等级 ──────────────────────────────────────────────
# 绿区：自主执行，不拦截
# 黄区：执行前审核日志，可继续
# 红区：必须拦截，等待主公确认

RISK_LEVELS = {
    "green": "绿区 · 自主执行",
    "yellow": "黄区 · 审核日志",
    "red": "红区 · 必须拦截",
}

# ── 红区操作（必须拦截）────────────────────────────────────────
RED_ZONE_PATTERNS = [
    # 数据毁灭
    r"rm\s+-rf\s+/",
    r"DROP\s+(TABLE|DATABASE)",
    r"DELETE\s+FROM\s+(users|memos|audit_logs|reset_tokens|export_tokens)\b",
    r"TRUNCATE\s+(TABLE\s+)?(users|memos|audit_logs)",
    r"mkfs\.",
    r"dd\s+if=",
    # 权限变更
    r"chmod\s+777\s+/",
    r"chown\s+-R\s+/",
    # 权限提升（SQL注入/越权）
    r"UPDATE\s+\S+\s+SET\s+.*role\s*=\s*['\"]?(super_admin|admin)['\"]?",
    r"GRANT\s+ALL\s+",
    r"ALTER\s+(USER|ROLE)\s+.*SUPERUSER",
    r"ALTER\s+TABLE\s+\S+\s+OWNER\s+TO",
    # 系统危险操作
    r"shutdown",
    r"reboot",
    r"init\s+[0-6]",
    r"systemctl\s+(stop|disable)\s+(postgresql|ssh)",
    # 网络暴露
    r"iptables\s+-F",
    r"ufw\s+disable",
    # 密钥泄漏
    r"curl.*\|\s*bash",
    r"wget.*\|\s*sh",
    r"eval\s+.*\$",
]

# ── 黄区操作（需审核日志）──────────────────────────────────────
YELLOW_ZONE_PATTERNS = [
    r"pip\s+install",
    r"npm\s+install\s+-g",
    r"apt\s+install",
    r"git\s+push",
    r"docker\s+(run|build)",
    r"systemctl\s+(start|enable|restart)",
    r"sudo\s+",
    r"ollama\s+pull",
    r"psql.*-c\s+",
    # 数据修改操作（非提权，正常业务）
    r"UPDATE\s+\S+\s+SET\s+",
    r"INSERT\s+INTO\s+",
    r"DELETE\s+FROM\s+\S+\s+WHERE",
]

# ── 绿区操作（自主执行）────────────────────────────────────────
GREEN_ZONE_PATTERNS = [
    r"ls\b",
    r"cat\b",
    r"echo\b",
    r"pwd\b",
    r"find\b",
    r"grep\b",
    r"python3?\b",
    r"pytest\b",
    r"git\s+(status|diff|log|branch)",
    r"curl\s+-s.*localhost",
    r"pg_isready",
    r"ollama\s+list",
    r"ollama\s+show",
    r"pip\s+list",
    r"npm\s+list",
    r"ps\s+",
    r"df\s+",
    r"free\s+",
    r"ss\s+",
]

# 审核日志路径
AUDIT_LOG_PATH = os.path.join(BASE_DIR, "data", "audit.jsonl")
os.makedirs(os.path.dirname(AUDIT_LOG_PATH), exist_ok=True)
