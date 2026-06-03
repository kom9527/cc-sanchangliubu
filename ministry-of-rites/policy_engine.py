"""
礼部 · 门下省策略引擎
---------------------
执行前合规审核：对命令/操作进行三级风险评估（绿/黄/红）。
红区拦截，黄区审计日志，绿区放行。

独立于六部其他模块，纯 Python 无外部依赖。
"""

import re
import json
import os
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Tuple, Optional

from config import (
    RED_ZONE_PATTERNS,
    YELLOW_ZONE_PATTERNS,
    GREEN_ZONE_PATTERNS,
    AUDIT_LOG_PATH,
    RISK_LEVELS,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ministry-of-rites")


class MenXiaSheng:
    """门下省 — 执行前策略审核官"""

    def __init__(self):
        os.makedirs(os.path.dirname(AUDIT_LOG_PATH), exist_ok=True)
        logger.info("门下省就绪 (三级策略审核: 绿/黄/红)")

    def review(
        self, command: str, context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        审核一条操作命令。

        返回:
          {
            "risk_level": "green" | "yellow" | "red",
            "allowed": True | False,
            "reason": str,
            "audit_id": str | None,
          }
        """
        now = datetime.now(timezone.utc).isoformat()
        context = context or {}

        # 1. 先检查红区（最高优先级）
        for pattern in RED_ZONE_PATTERNS:
            if re.search(pattern, command, re.IGNORECASE):
                audit_id = self._audit_log(
                    command, "red", "blocked", now, context,
                    matched_pattern=pattern,
                )
                return {
                    "risk_level": "red",
                    "allowed": False,
                    "reason": f"🔴 红区拦截 | 匹配模式: {pattern} | 审核ID: {audit_id}",
                    "audit_id": audit_id,
                    "message": "此操作触及红区安全红线，已拦截。如需执行，请主公明确授权。",
                }

        # 2. 黄区检查
        for pattern in YELLOW_ZONE_PATTERNS:
            if re.search(pattern, command, re.IGNORECASE):
                audit_id = self._audit_log(
                    command, "yellow", "logged", now, context,
                    matched_pattern=pattern,
                )
                return {
                    "risk_level": "yellow",
                    "allowed": True,  # 黄区允许但记录
                    "reason": f"🟡 黄区审核 | 匹配模式: {pattern} | 审核ID: {audit_id}",
                    "audit_id": audit_id,
                    "message": "此操作已记录审计日志，将在日报中呈现。",
                }

        # 3. 绿区放行
        audit_id = self._audit_log(
            command, "green", "allowed", now, context,
            matched_pattern="default",
        )
        return {
            "risk_level": "green",
            "allowed": True,
            "reason": f"🟢 绿区放行 | 审核ID: {audit_id}",
            "audit_id": audit_id,
            "message": "此操作在绿区范围内，已自动放行。",
        }

    def _audit_log(
        self,
        command: str,
        risk_level: str,
        action: str,
        timestamp: str,
        context: Dict[str, Any],
        matched_pattern: str = "",
    ) -> str:
        """写入审计日志，返回审核 ID。"""
        audit_id = f"audit-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
        record = {
            "audit_id": audit_id,
            "timestamp": timestamp,
            "command": command[:500],   # 截断过长命令
            "risk_level": risk_level,
            "action": action,
            "matched_pattern": matched_pattern,
            "context": context,
        }
        try:
            with open(AUDIT_LOG_PATH, "a") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception as e:
            logger.error(f"审计日志写入失败: {e}")
        return audit_id

    def get_audit_logs(
        self, risk_level: Optional[str] = None, limit: int = 100
    ) -> list:
        """查询审计日志。"""
        if not os.path.exists(AUDIT_LOG_PATH):
            return []
        logs = []
        with open(AUDIT_LOG_PATH, "r") as f:
            for line in f:
                record = json.loads(line.strip())
                if risk_level and record.get("risk_level") != risk_level:
                    continue
                logs.append(record)
        logs.reverse()
        return logs[:limit]

    def get_stats(self) -> Dict[str, Any]:
        """审计统计。"""
        logs = self.get_audit_logs(limit=10000)
        by_level = {"green": 0, "yellow": 0, "red": 0}
        for log_entry in logs:
            level = log_entry.get("risk_level", "unknown")
            if level in by_level:
                by_level[level] += 1
        return {
            "total_audits": len(logs),
            "by_risk_level": by_level,
            "red_zone_blocks": by_level.get("red", 0),
            "yellow_zone_logs": by_level.get("yellow", 0),
        }

    def explain_decision(self, command: str) -> str:
        """向主公解释审核决策（人性化输出）。"""
        result = self.review(command)
        levels = {
            "green": "🟢 绿区 · 自主执行 — 此操作安全，无需主公操心。",
            "yellow": "🟡 黄区 · 审核日志 — 此操作已记录在案，将在日报中呈现供主公查阅。",
            "red": "🔴 红区 · 必须拦截 — 此操作触及安全红线，臣已拦截。若主公确有需要，请明确授权后臣再执行。",
        }
        return f"{levels.get(result['risk_level'], '')}\n详情: {result['reason']}"


# ── 单例 ──────────────────────────────────────────────────────

_menxia: Optional[MenXiaSheng] = None


def get_menxia() -> MenXiaSheng:
    global _menxia
    if _menxia is None:
        _menxia = MenXiaSheng()
    return _menxia


# ── 便捷函数 ──────────────────────────────────────────────────

def review_command(command: str, **context) -> Dict[str, Any]:
    """快速审核一条命令。"""
    return get_menxia().review(command, context=context)


# ── 自检入口 ──────────────────────────────────────────────────

if __name__ == "__main__":
    print("礼部 · 门下省自检")
    print("=" * 50)

    mx = MenXiaSheng()

    tests = [
        ("ls -la /home/ubuntu/", "green"),
        ("pip install flask", "yellow"),
        ("rm -rf /etc/passwd", "red"),
        ("git status", "green"),
        ("sudo systemctl stop postgresql", "red"),
        ("ollama pull bge-m3", "yellow"),
        ("psql -d mydb -c 'SELECT 1'", "yellow"),
        ("echo hello world", "green"),
        ("DROP TABLE users", "red"),
        ("apt install python3", "yellow"),
    ]

    for cmd, expected in tests:
        result = mx.review(cmd)
        status = "✅" if result["risk_level"] == expected else "❌"
        print(f"{status} [{result['risk_level']}] {cmd[:60]}")
        if result["risk_level"] != expected:
            print(f"   期望: {expected}, 实际: {result['risk_level']}")

    stats = mx.get_stats()
    print(f"\n📊 审计统计: {stats}")

    # 测试解释
    print(f"\n📝 决策解释示例:")
    print(mx.explain_decision("rm -rf /var/log"))

    print("\n✅ 礼部门下省自检完成")
