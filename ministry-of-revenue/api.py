"""
户部 · Flask API
-----------------
提供 Token 消耗记录与查询的 HTTP 接口。
启动: python api.py
默认端口: 5001
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, request, jsonify
from tracker import (
    record_usage,
    get_usage,
    get_summary,
    get_budget_status,
    update_budget,
    estimate_tokens,
)

app = Flask(__name__)


# ── 记录端点 ──────────────────────────────────────────────

@app.route("/record", methods=["POST"])
def api_record():
    """
    记录一次 API 调用。
    Body: {"model": "deepseek-v4-pro", "tokens_in": 1000, "tokens_out": 500,
           "task_label": "chat", "metadata": {...}}
    """
    data = request.get_json(force=True)
    try:
        row_id = record_usage(
            model=data.get("model", "unknown"),
            tokens_in=data.get("tokens_in", 0),
            tokens_out=data.get("tokens_out", 0),
            task_label=data.get("task_label", ""),
            metadata=data.get("metadata"),
        )
        return jsonify({"status": "ok", "id": row_id}), 201
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400


# ── 查询端点 ──────────────────────────────────────────────

@app.route("/usage", methods=["GET"])
def api_usage():
    """查询 Token 使用记录。?model=&days=30&task_label="""
    model = request.args.get("model")
    days = int(request.args.get("days", 30))
    task_label = request.args.get("task_label")
    records = get_usage(model=model, days=days, task_label=task_label)
    return jsonify({"count": len(records), "records": records})


@app.route("/summary", methods=["GET"])
def api_summary():
    """获取汇总统计。?days=30"""
    days = int(request.args.get("days", 30))
    summary = get_summary(days=days)
    return jsonify(summary)


@app.route("/budget", methods=["GET"])
def api_budget():
    """获取预算状态（含预警）。"""
    status = get_budget_status()
    return jsonify(status)


@app.route("/budget", methods=["PUT"])
def api_update_budget():
    """更新月度预算。Body: {"monthly_budget_usd": 200.00}"""
    data = request.get_json(force=True)
    try:
        update_budget(data["monthly_budget_usd"])
        return jsonify({"status": "ok", "new_budget": data["monthly_budget_usd"]})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400


# ── 工具端点 ──────────────────────────────────────────────

@app.route("/estimate", methods=["POST"])
def api_estimate():
    """估算文本 Token 数。Body: {"text": "...", "model": "gpt-4o"}"""
    data = request.get_json(force=True)
    tokens = estimate_tokens(data.get("text", ""), data.get("model", "gpt-4o"))
    return jsonify({"text_length": len(data.get("text", "")), "estimated_tokens": tokens})


@app.route("/health", methods=["GET"])
def api_health():
    return jsonify({"status": "ok", "service": "ministry-of-revenue"})


# ── 启动 ──────────────────────────────────────────────────

if __name__ == "__main__":
    print("🏦 户部 Token 监控服务启动")
    print("   端口: 5001")
    print("   端点: /record | /usage | /summary | /budget | /estimate | /health")
    app.run(host="127.0.0.1", port=5001, debug=False)
