"""
户部 · 配置
-----------
Token 价格表、预算阈值、80% 预警联动。
"""

# 模型 Token 价格（USD / 百万 tokens）
MODEL_PRICING = {
    "deepseek-v4-pro":     {"input": 2.50, "output": 10.00},
    "claude-opus-4-8":     {"input": 15.00, "output": 75.00},
    "claude-sonnet-4-6":   {"input": 3.00, "output": 15.00},
    "claude-haiku-4-5":    {"input": 0.80, "output": 4.00},
    "gpt-4o":              {"input": 2.50, "output": 10.00},
    "gpt-4o-mini":         {"input": 0.15, "output": 0.60},
    "default":             {"input": 2.50, "output": 10.00},
}

# 月度预算（USD）
MONTHLY_BUDGET_USD = 100.00

# 预警阈值（80% = "不倾国库"红线联动）
WARNING_THRESHOLD = 0.80
CRITICAL_THRESHOLD = 0.90

# 数据库路径
import os
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "treasury.db")
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
