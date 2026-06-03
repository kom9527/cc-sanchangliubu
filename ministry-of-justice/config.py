"""
刑部 · 配置
-----------
OpenTelemetry GenAI 追踪 + 户部联动参数。
"""

import os

# 封地路径
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(BASE_DIR, "data"), exist_ok=True)

# ── 户部联动 ──────────────────────────────────────────────────
REVENUE_API_URL = "http://localhost:5001"

# ── OpenTelemetry ─────────────────────────────────────────────
OTEL_ENABLED = True
SPAN_STORE_PATH = os.path.join(BASE_DIR, "data", "spans.jsonl")

# ── OTLP 导出（Jaeger / Prometheus / Grafana 等）─────────────
# 设置为空字符串可禁用 OTLP 导出
OTLP_ENABLED = True
OTLP_ENDPOINT = "http://localhost:4318/v1/traces"  # OTLP HTTP 协议
# OTLP gRPC: "http://localhost:4317"
# Jaeger: "http://localhost:4318/v1/traces"
# Prometheus 需额外配置，推荐用 Grafana Agent 中转

# ── LLM 标识 ──────────────────────────────────────────────────
LLM_SYSTEM = "deepseek"
CURRENT_MODEL = "deepseek-v4-pro"

# ── 支持的 GenAI Span 类型 ────────────────────────────────────
SPAN_KINDS = ["LLM", "TOOL", "EMBEDDING", "CHAIN", "AGENT", "RETRIEVER"]
