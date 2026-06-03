"""
北镇抚司 · 历史趋势分析
======================
每次战后自动计算：
  - 各部响应时间的七日移动平均
  - Token偏差率的月度变化
  - 重复调用次数的时间分布
  - 月度效能趋势报告

用法:
  from trends import TrendAnalyzer
  analyzer = TrendAnalyzer()
  report = analyzer.analyze()  # 基于北镇抚司历史报告数据
"""

import os
import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional
from collections import defaultdict

import requests

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("beizhenfusi.trends")

REVENUE_API = "http://localhost:5001"
REPORT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")
TRENDS_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(TRENDS_DATA_DIR, exist_ok=True)


class TrendAnalyzer:
    """历史趋势分析师 — 不只诊断当下，更追踪病情演化。"""

    def __init__(self):
        self.now = datetime.now(timezone.utc)
        os.makedirs(REPORT_DIR, exist_ok=True)
        os.makedirs(TRENDS_DATA_DIR, exist_ok=True)
        logger.info("趋势分析师就绪")

    # ── 七日移动平均：响应时间 ──────────────────────────

    def response_time_7day_ma(self) -> Dict[str, Any]:
        """
        计算各部响应时间的七日移动平均。
        基于北镇抚司历史报告中的 ministry 响应数据。
        """
        reports = self._load_historical_reports(days=7)
        ministry_times: Dict[str, List[float]] = defaultdict(list)

        for r in reports:
            ministries = r.get("尸位素餐", {}).get("ministries", {})
            for name, info in ministries.items():
                ms = info.get("response_ms")
                if ms is not None:
                    ministry_times[name].append(ms)

        result = {}
        for name, times in ministry_times.items():
            if times:
                avg_7d = sum(times) / len(times)
                trend = "stable"
                if len(times) >= 3:
                    recent_avg = sum(times[-3:]) / 3
                    older_avg = sum(times[:3]) / 3 if len(times) >= 6 else sum(times[:-3]) / max(len(times) - 3, 1)
                    if recent_avg > older_avg * 1.2:
                        trend = "degrading"
                    elif recent_avg < older_avg * 0.8:
                        trend = "improving"
                result[name] = {
                    "avg_response_ms_7d": round(avg_7d, 1),
                    "samples": len(times),
                    "trend": trend,
                }
        return {
            "checked_at": self.now.isoformat(),
            "metric": "response_time_7day_moving_average",
            "ministries": result,
            "total_reports_analyzed": len(reports),
        }

    # ── 月度Token偏差率变化 ──────────────────────────────

    def token_deviation_monthly(self) -> Dict[str, Any]:
        """
        计算Token预估/实际偏差率的月度变化趋势。
        从户部API获取历史记录，按日聚合计算偏差率。
        """
        try:
            resp = requests.get(f"{REVENUE_API}/usage?days=30", timeout=15)
            records = resp.json().get("records", [])
        except Exception as e:
            logger.warning(f"户部查询失败: {e}")
            return {"error": str(e), "checked_at": self.now.isoformat()}

        # 按日期聚合预估和实际
        daily: Dict[str, Dict[str, int]] = defaultdict(lambda: {"est": 0, "act": 0})
        for r in records:
            label = r.get("task_label", "")
            tokens = r.get("tokens_in", 0) + r.get("tokens_out", 0)
            day = r.get("recorded_at", "")[:10]
            if "预估" in label:
                daily[day]["est"] += tokens
            elif "实际" in label:
                daily[day]["act"] += tokens

        deviations = []
        for day in sorted(daily.keys()):
            d = daily[day]
            if d["est"] > 0 and d["act"] > 0:
                ratio = d["act"] / d["est"]
                deviations.append({
                    "date": day,
                    "estimated": d["est"],
                    "actual": d["act"],
                    "deviation_ratio": round(ratio, 2),
                    "within_bounds": ratio <= 2.0,
                })

        # 计算月度趋势
        trend = "stable"
        if len(deviations) >= 3:
            recent_ratios = [d["deviation_ratio"] for d in deviations[-3:]]
            older_ratios = [d["deviation_ratio"] for d in deviations[:3]]
            avg_recent = sum(recent_ratios) / len(recent_ratios)
            avg_older = sum(older_ratios) / len(older_ratios)
            if avg_recent > avg_older * 1.2:
                trend = "worsening"
            elif avg_recent < avg_older * 0.8:
                trend = "improving"

        return {
            "checked_at": self.now.isoformat(),
            "metric": "token_deviation_monthly",
            "daily_deviations": deviations[-30:],
            "total_days": len(deviations),
            "avg_deviation_ratio": round(sum(d["deviation_ratio"] for d in deviations) / max(len(deviations), 1), 2),
            "trend": trend,
        }

    # ── 重复调用时间分布 ──────────────────────────────────

    def duplicate_call_distribution(self) -> Dict[str, Any]:
        """分析重复调用次数的时间分布（按小时/按天）。"""
        try:
            resp = requests.get(f"{REVENUE_API}/usage?days=14", timeout=15)
            records = resp.json().get("records", [])
        except Exception as e:
            return {"error": str(e)}

        # 按标签+小时聚合
        hourly: Dict[str, int] = defaultdict(int)
        for r in records:
            ts = r.get("recorded_at", "")
            hour = ts[:13] if len(ts) >= 13 else "unknown"
            hourly[hour] += 1

        # 标记重复高峰时段（超过均值2倍）
        avg_per_hour = sum(hourly.values()) / max(len(hourly), 1)
        peak_hours = [
            {"hour": h, "calls": c, "is_peak": c > avg_per_hour * 2}
            for h, c in sorted(hourly.items())[-48:]
        ]

        return {
            "checked_at": self.now.isoformat(),
            "metric": "duplicate_call_distribution",
            "avg_calls_per_hour": round(avg_per_hour, 1),
            "peak_hours": [p for p in peak_hours if p["is_peak"]],
            "hourly_distribution": peak_hours[-24:],
        }

    # ── 月度效能趋势报告 ──────────────────────────────────

    def monthly_trend_report(self) -> Dict[str, Any]:
        """生成月度效能趋势报告：一股脑呈现所有趋势数据。"""
        return {
            "generated_at": self.now.isoformat(),
            "report_type": "月度效能趋势报告",
            "response_time_7day_ma": self.response_time_7day_ma(),
            "token_deviation_monthly": self.token_deviation_monthly(),
            "duplicate_call_distribution": self.duplicate_call_distribution(),
        }

    # ── 内部工具 ──────────────────────────────────────────

    def _load_historical_reports(self, days: int = 7) -> List[Dict]:
        """加载历史监察报告。"""
        cutoff = self.now - timedelta(days=days)
        reports = []
        if not os.path.exists(REPORT_DIR):
            return reports
        for fname in sorted(os.listdir(REPORT_DIR)):
            if not fname.endswith(".json"):
                continue
            fpath = os.path.join(REPORT_DIR, fname)
            try:
                with open(fpath, "r") as f:
                    data = json.load(f)
                gen_time = data.get("generated_at", "")
                if gen_time:
                    gen_dt = datetime.fromisoformat(gen_time)
                    if gen_dt >= cutoff:
                        reports.append(data)
            except Exception:
                pass
        return reports

    def save_trend_snapshot(self, data: Dict) -> str:
        """保存趋势快照到data目录。"""
        ts = self.now.strftime("%Y%m%d-%H%M%S")
        path = os.path.join(TRENDS_DATA_DIR, f"trend-{ts}.json")
        with open(path, "w") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info(f"趋势快照已保存: {path}")
        return path


# ── CLI 自检 ──────────────────────────────────────────────────

if __name__ == "__main__":
    print("北镇抚司 · 历史趋势分析 自检")
    print("=" * 50)

    analyzer = TrendAnalyzer()

    print("\n📊 七日移动平均（响应时间）...")
    r7 = analyzer.response_time_7day_ma()
    for name, info in r7.get("ministries", {}).items():
        print(f"  {name:15s} avg={info['avg_response_ms_7d']:.0f}ms samples={info['samples']} trend={info['trend']}")

    print("\n📈 Token偏差率月度变化...")
    td = analyzer.token_deviation_monthly()
    print(f"  日均偏差率: {td.get('avg_deviation_ratio', 'N/A')}")
    print(f"  趋势: {td.get('trend', 'N/A')}")
    if td.get("daily_deviations"):
        for d in td["daily_deviations"][-5:]:
            flag = "⚠️" if not d["within_bounds"] else "✅"
            print(f"  {flag} {d['date']}: 预估{d['estimated']}→实际{d['actual']} ({d['deviation_ratio']}x)")

    print("\n📞 重复调用分布...")
    dc = analyzer.duplicate_call_distribution()
    print(f"  平均每小时调用: {dc.get('avg_calls_per_hour', 'N/A')}")
    peaks = dc.get("peak_hours", [])
    print(f"  高峰时段: {len(peaks)} 个")
    for p in peaks[:3]:
        print(f"    {p['hour']}: {p['calls']} calls")

    print("\n📋 月度趋势报告生成...")
    monthly = analyzer.monthly_trend_report()
    path = analyzer.save_trend_snapshot(monthly)
    print(f"  已保存: {path}")

    print("\n✅ 趋势分析自检完成")
