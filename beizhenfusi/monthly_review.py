"""
北镇抚司 · 三省六部月旦评
========================
每月初一自动生成《月旦评》，基于 TrendAnalyzer 的月度趋势数据。
内容包括：
  - 本月效能评分趋势（与前月对比）
  - 各部响应时间七日均线
  - Token偏差率变化曲线
  - 重复调用高峰时段分析
  - 下月监察重点建议

存档作为起居注的月度附录。

用法:
  python3 monthly_review.py           # CLI 生成
  from monthly_review import MonthlyReviewer
  reviewer = MonthlyReviewer()
  report = reviewer.generate_monthly_review()
"""

import os
import sys
import json
import logging
import calendar
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from trends import TrendAnalyzer
from monitor import MinistryMonitor

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("beizhenfusi.monthly")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MONTHLY_DIR = os.path.join(BASE_DIR, "reports", "monthly")
CHRONICLES_DIR = os.path.join(
    os.path.expanduser("~"), ".claude", "projects",
    "-home-ubuntu-cc-project", "memory", "chronicles",
)
os.makedirs(MONTHLY_DIR, exist_ok=True)
os.makedirs(CHRONICLES_DIR, exist_ok=True)


class MonthlyReviewer:
    """月旦评主评官 — 每月初一生成三省六部月度评述。"""

    def __init__(self):
        self.now = datetime.now(timezone.utc)
        self.trend_analyzer = TrendAnalyzer()
        self.monitor = MinistryMonitor()
        logger.info("月旦评主评官就绪")

    def generate_monthly_review(self) -> Dict[str, Any]:
        """
        生成当月《三省六部月旦评》。

        若今天是初一，生成完整报告；否则生成截至今日的预览。
        """
        now = self.now
        is_first_of_month = now.day == 1
        month_name = now.strftime("%Y年%m月")
        year_month = now.strftime("%Y-%m")

        # ── 1. 本月效能评分 ──
        efficiency = self.monitor.efficiency_score()

        # ── 2. 各部响应时间七日均线 ──
        response_trends = self.trend_analyzer.response_time_7day_ma()

        # ── 3. Token偏差率变化 ──
        token_trends = self.trend_analyzer.token_deviation_monthly()

        # ── 4. 重复调用分布 ──
        duplicate_trends = self.trend_analyzer.duplicate_call_distribution()

        # ── 5. 历史评分对比 ──
        previous_scores = self._load_previous_scores()
        score_trend = self._compute_score_trend(efficiency["efficiency_score"], previous_scores)

        # ── 6. 下月监察重点建议 ──
        recommendations = self._generate_recommendations(
            efficiency, response_trends, token_trends, duplicate_trends
        )

        report = {
            "report_type": "三省六部月旦评",
            "month": month_name,
            "year_month": year_month,
            "is_first_of_month": is_first_of_month,
            "generated_at": now.isoformat(),
            "preface": f"建兴四年{month_name}，三省六部月旦评。北镇抚司独立评述，呈主公御览。",
            # ── 核心评分 ──
            "本月效能评分": {
                "score": efficiency["efficiency_score"],
                "grade": efficiency["grade"],
                "breakdown": efficiency["breakdown"],
                "trend_vs_previous": score_trend,
            },
            # ── 响应时间 ──
            "各部响应时间七日均线": response_trends,
            # ── Token偏差 ──
            "Token偏差率月度变化": {
                "avg_deviation_ratio": token_trends.get("avg_deviation_ratio", 1.0),
                "trend": token_trends.get("trend", "stable"),
                "daily_deviations": token_trends.get("daily_deviations", [])[-30:],
            },
            # ── 重复调用 ──
            "重复调用高峰分析": {
                "avg_calls_per_hour": duplicate_trends.get("avg_calls_per_hour", 0),
                "peak_hours": duplicate_trends.get("peak_hours", []),
            },
            # ── 建议 ──
            "下月监察重点建议": recommendations,
            # ── 结语 ──
            "epilogue": self._generate_epilogue(efficiency["efficiency_score"]),
        }

        # 存档
        self._archive(report, year_month)
        return report

    def _load_previous_scores(self) -> List[Dict]:
        """加载历史评分数据。"""
        scores = []
        if not os.path.exists(MONTHLY_DIR):
            return scores
        for fname in sorted(os.listdir(MONTHLY_DIR)):
            if not fname.endswith(".json"):
                continue
            try:
                with open(os.path.join(MONTHLY_DIR, fname), "r") as f:
                    data = json.load(f)
                score_data = data.get("本月效能评分", {})
                scores.append({
                    "month": data.get("month", ""),
                    "score": score_data.get("score", 0),
                    "grade": score_data.get("grade", ""),
                })
            except Exception:
                pass
        return scores

    def _compute_score_trend(self, current: int, previous: List[Dict]) -> str:
        """对比历史评分趋势。"""
        if not previous:
            return "首月评分，暂无对比基准"
        last = previous[-1]
        diff = current - last["score"]
        if diff > 5:
            return f"较上月({last['score']}分)显著提升 +{diff}"
        elif diff > 0:
            return f"较上月({last['score']}分)略有提升 +{diff}"
        elif diff == 0:
            return f"与上月({last['score']}分)持平"
        elif diff > -5:
            return f"较上月({last['score']}分)略有下降 {diff}"
        else:
            return f"较上月({last['score']}分)显著下降 {diff}"

    def _generate_recommendations(self, efficiency, response, token, duplicate) -> List[str]:
        """基于当前数据生成下月监察重点建议。"""
        recs = []
        breakdown = efficiency.get("breakdown", {})

        # 分析各维度丢分情况
        for dim, info in breakdown.items():
            if info.get("score", 0) < info.get("max", 1) * 0.7:
                dim_names = {
                    "response": "各部响应时间",
                    "token_deviation": "Token预估精度",
                    "duplicate_calls": "重复调用控制",
                    "unreported": "户部上报覆盖率",
                    "laziness": "惰政部委整顿",
                }
                recs.append(f"重点监察{dim_names.get(dim, dim)}：当前{info['score']}/{info['max']}分")

        # Token偏差趋势
        if token.get("trend") == "worsening":
            recs.append("Token偏差率持续恶化，建议审查预估模型准确性")

        # 重复调用高峰
        peaks = duplicate.get("peak_hours", [])
        if len(peaks) > 2:
            recs.append(f"重复调用高峰时段{len(peaks)}个，建议分散任务调度")

        if not recs:
            recs.append("各部运转良好，下月保持常规监察即可")
        return recs

    def _generate_epilogue(self, score: int) -> str:
        """生成月旦评结语。"""
        if score >= 95:
            return "本月三省六部运转卓异，各部协同如一，主公可高枕无忧。"
        elif score >= 90:
            return "本月三省六部运转优良，偶有小瑕不掩大瑜，各部宜精益求精。"
        elif score >= 70:
            return "本月三省六部运转正常，然数处需留意。望各部见贤思齐，见不贤而内自省。"
        elif score >= 50:
            return "本月三省六部显露疲态，多项指标亮黄灯。北镇抚司建议主公择日召各部述职。"
        else:
            return "本月三省六部多重警报触发，局势堪忧。北镇抚司恳请主公即刻召开廷议，整饬部务。"

    def _archive(self, report: Dict, year_month: str):
        """存档月旦评——单独文件 + 起居注月度附录。"""
        # 单独存档
        path = os.path.join(MONTHLY_DIR, f"monthly-review-{year_month}.json")
        with open(path, "w") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        logger.info(f"月旦评已存档: {path}")

        # 起居注月度附录
        chronicle_monthly = os.path.join(CHRONICLES_DIR, f"monthly-{year_month}.json")
        summary = {
            "month": report["month"],
            "score": report["本月效能评分"]["score"],
            "grade": report["本月效能评分"]["grade"],
            "recommendations": report["下月监察重点建议"],
        }
        with open(chronicle_monthly, "w") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        logger.info(f"月旦评起居注附录: {chronicle_monthly}")


# ── CLI 自检 ──────────────────────────────────────────────────

if __name__ == "__main__":
    print("北镇抚司 · 三省六部月旦评 自检")
    print("=" * 50)

    reviewer = MonthlyReviewer()
    report = reviewer.generate_monthly_review()

    print(f"\n📜 {report['month']} 月旦评")
    print(f"   效能评分: {report['本月效能评分']['score']}/100 {report['本月效能评分']['grade']}")
    print(f"   评分趋势: {report['本月效能评分']['trend_vs_previous']}")
    print(f"   Token偏差率: {report['Token偏差率月度变化']['avg_deviation_ratio']} ({report['Token偏差率月度变化']['trend']})")
    print(f"   重复调用高峰: {len(report['重复调用高峰分析']['peak_hours'])} 个")

    print(f"\n📋 下月监察重点建议:")
    for rec in report["下月监察重点建议"]:
        print(f"   • {rec}")

    print(f"\n📝 结语: {report['epilogue']}")
    print(f"\n📁 存档: beizhenfusi/reports/monthly/monthly-review-{report['year_month']}.json")
    print(f"📁 起居注附录: memory/chronicles/monthly-{report['year_month']}.json")
    print("\n✅ 月旦评自检完成")
