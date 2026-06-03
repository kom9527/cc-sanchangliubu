"""
北镇抚司 · 效能监察模块
======================
独立于 CC 的效能审计。提供：
  - check_laziness(): 各部 HTTP 健康检查 + systemctl 状态
  - check_token_waste(): 户部预估 vs 实际消耗对比

用法:
  from monitor import MinistryMonitor
  monitor = MinistryMonitor()
  laziness = monitor.check_laziness()
  waste = monitor.check_token_waste()
"""

import os
import json
import time
import logging
import subprocess
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional

import requests

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("beizhenfusi.monitor")

# ── 配置 ──────────────────────────────────────────────────────

REVENUE_API = "http://localhost:5001"
# 各部监控目标
MINISTRY_ENDPOINTS = {
    "户部": {"url": f"{REVENUE_API}/health", "method": "GET", "timeout": 5},
    "兵部": {"url": "http://localhost:5002/mcp", "method": "GET", "timeout": 5},
    "Ollama": {"url": "http://localhost:11434/api/tags", "method": "GET", "timeout": 5},
    "PostgreSQL": {"host": "localhost", "port": 5432, "timeout": 3},
}

SYSTEMD_SERVICES = [
    "ollama.service",
    "postgresql@16-main.service",
    "ministry-of-revenue.service",
    "ministry-of-war.service",
    "beizhenfusi.service",
]


class MinistryMonitor:
    """北镇抚司效能监察使。"""

    def __init__(self):
        self.last_laziness: Optional[Dict] = None
        self.last_waste: Optional[Dict] = None
        logger.info("效能监察使就绪")

    # ── 尸位素餐检查 ──────────────────────────────────────

    def check_laziness(self) -> Dict[str, Any]:
        """
        检查各部是否响应，是否存在"尸位素餐"（服务在线但不产出）。

        返回:
          {
            "checked_at": str,
            "ministries": {name: {status, response_ms, ...}},
            "systemd_services": {name: {active, enabled, ...}},
            "idle_score": int,  # 空闲评分（越低越勤勉）
            "lazy_ministries": [str],  # 不响应/超时的部
          }
        """
        now = datetime.now(timezone.utc)
        ministries = {}
        lazy = []

        # ── HTTP 健康检查 ──
        for name, cfg in MINISTRY_ENDPOINTS.items():
            try:
                start = time.monotonic()
                if name == "PostgreSQL":
                    import socket
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.settimeout(cfg["timeout"])
                    result = sock.connect_ex((cfg["host"], cfg["port"]))
                    sock.close()
                    ok = result == 0
                    response_ms = (time.monotonic() - start) * 1000
                    ministries[name] = {
                        "status": "healthy" if ok else "unreachable",
                        "response_ms": round(response_ms, 1),
                        "endpoint": f"{cfg['host']}:{cfg['port']}",
                    }
                else:
                    resp = requests.request(
                        cfg["method"], cfg["url"], timeout=cfg["timeout"]
                    )
                    response_ms = (time.monotonic() - start) * 1000
                    ministries[name] = {
                        "status": "healthy" if resp.status_code < 500 else "degraded",
                        "http_code": resp.status_code,
                        "response_ms": round(response_ms, 1),
                        "endpoint": cfg["url"],
                    }
            except requests.ConnectionError:
                ministries[name] = {"status": "unreachable", "response_ms": None, "endpoint": cfg.get("url", "")}
                lazy.append(name)
            except Exception as e:
                ministries[name] = {"status": "error", "error": str(e)[:100], "endpoint": cfg.get("url", "")}
                lazy.append(name)

        # ── systemd 状态 ──
        services = {}
        for svc in SYSTEMD_SERVICES:
            try:
                r = subprocess.run(
                    ["systemctl", "is-active", svc],
                    capture_output=True, text=True, timeout=5,
                )
                active = r.stdout.strip() == "active"
                services[svc] = {
                    "active": active,
                    "status": r.stdout.strip(),
                }
                if not active:
                    lazy.append(svc)
            except Exception as e:
                services[svc] = {"active": False, "error": str(e)[:100]}
                lazy.append(svc)

        # ── 计算空闲评分 ──
        idle_score = len(lazy)  # 简单计数

        result = {
            "checked_at": now.isoformat(),
            "ministries": ministries,
            "systemd_services": services,
            "idle_score": idle_score,
            "lazy_ministries": lazy,
        }
        self.last_laziness = result
        return result

    # ── 粮草贪墨检查 ──────────────────────────────────────

    def check_token_waste(self) -> Dict[str, Any]:
        """
        检查 Token 消耗是否存在浪费或绕行。

        比对户部记录中的预估/实际、重复调用、连续未上报等。

        返回:
          {
            "checked_at": str,
            "comparisons": [...],
            "duplicate_calls": int,
            "unreported_gap": int,  # 连续未上报次数
            "waste_detected": bool,
            "waste_details": [str],
          }
        """
        now = datetime.now(timezone.utc)
        waste_details = []

        # ── 查询户部记录 ──
        try:
            resp = requests.get(f"{REVENUE_API}/usage?days=7", timeout=10)
            records = resp.json().get("records", [])
        except Exception as e:
            logger.warning(f"户部查询失败: {e}")
            return {
                "checked_at": now.isoformat(),
                "error": f"户部不可达: {e}",
                "waste_detected": False,
            }

        # ── 预估 vs 实际对比 ──
        estimates = {}
        actuals = {}
        for r in records:
            label = r.get("task_label", "")
            if "预估" in label:
                base = label.replace("-预估", "").replace("预估", "")
                estimates[base] = estimates.get(base, 0) + r.get("tokens_in", 0) + r.get("tokens_out", 0)
            elif "实际" in label:
                base = label.replace("-实际消耗", "").replace("实际", "")
                actuals[base] = actuals.get(base, 0) + r.get("tokens_in", 0) + r.get("tokens_out", 0)

        comparisons = []
        for task, est_tokens in estimates.items():
            act_tokens = actuals.get(task, 0)
            if act_tokens > 0:
                ratio = act_tokens / max(est_tokens, 1)
                comparisons.append({
                    "task": task[:60],
                    "estimated_tokens": est_tokens,
                    "actual_tokens": act_tokens,
                    "ratio": round(ratio, 2),
                    "exceeded": ratio > 2.0,
                })
                if ratio > 2.0:
                    waste_details.append(
                        f"任务'{task[:40]}'实际消耗({act_tokens})超过预估({est_tokens})的{ratio:.1f}倍"
                    )

        # ── 多次重复调用检测 ──
        label_counts = {}
        for r in records:
            label = r.get("task_label", "")
            label_counts[label] = label_counts.get(label, 0) + 1
        duplicate_calls = sum(max(0, c - 3) for c in label_counts.values())  # 超过3次视为重复

        if duplicate_calls > 0:
            waste_details.append(f"检测到 {duplicate_calls} 次疑似重复调用")

        # ── 连续未上报检测 ──
        # 查找最近的非 self_test 记录之间的间隔
        real_records = [r for r in records if "self_test" not in r.get("task_label", "")]
        unreported_gap = 0
        if len(real_records) >= 2:
            # 简单启发式：如果最近两条记录之间时间差超过预期
            pass  # 保留接口，未来可增强

        waste_detected = len(waste_details) > 0

        result = {
            "checked_at": now.isoformat(),
            "comparisons": comparisons,
            "duplicate_calls": duplicate_calls,
            "unreported_gap": unreported_gap,
            "waste_detected": waste_detected,
            "waste_details": waste_details,
            "total_records_checked": len(records),
        }
        self.last_waste = result
        return result

    def random_spot_check(self, sample_rate: float = 0.10) -> Dict[str, Any]:
        """
        随机抽查：从户部日志中随机抽取 sample_rate（默认10%）的操作记录，
        独立复核Token消耗与响应时间是否与上报一致。

        若偏差超过30%，触发'监察异常'告警。
        """
        now = datetime.now(timezone.utc)
        try:
            import random
            resp = requests.get(f"{REVENUE_API}/usage?days=7", timeout=15)
            records = resp.json().get("records", [])
        except Exception as e:
            return {"checked_at": now.isoformat(), "error": str(e), "samples": 0}

        if not records:
            return {"checked_at": now.isoformat(), "samples": 0, "message": "无记录可抽查"}

        # 随机抽取 10%
        sample_size = max(1, int(len(records) * sample_rate))
        sampled = random.sample(records, min(sample_size, len(records)))

        anomalies = []
        for r in sampled:
            tokens_total = r.get("tokens_in", 0) + r.get("tokens_out", 0)
            cost = r.get("cost_usd", 0)
            # 复核: 检查token数与cost是否合理（简单启发式：token×价格≈cost）
            model = r.get("model", "default")
            # deepseek-v4-pro: input $2.50/M, output $10.00/M
            expected_cost_min = r.get("tokens_in", 0) * 0.000002  # 最低估算
            expected_cost_max = r.get("tokens_out", 0) * 0.000010
            expected_cost = expected_cost_min + expected_cost_max

            deviation = abs(cost - expected_cost) / max(expected_cost, 0.0001)
            if deviation > 0.30:  # 30%偏差阈值
                anomalies.append({
                    "record_id": r.get("id"),
                    "model": model,
                    "tokens_total": tokens_total,
                    "reported_cost": cost,
                    "expected_cost_approx": round(expected_cost, 6),
                    "deviation_pct": round(deviation * 100, 1),
                    "task_label": r.get("task_label", ""),
                })

        result = {
            "checked_at": now.isoformat(),
            "sample_rate": f"{sample_rate*100:.0f}%",
            "total_records": len(records),
            "sampled": len(sampled),
            "anomalies_found": len(anomalies),
            "anomalies": anomalies,
            "triggered": len(anomalies) > 0,
        }
        return result

    def efficiency_score(self, self_heal_omissions: int = 0) -> Dict[str, Any]:
        """
        三省六部效能评分（0-100分，七维度）。

        权重：
          - 部委响应时间（35分）：全部健康=35，每1个异常-8
          - Token偏差率（25分）：平均偏差≤1.0=25，每超0.2-5
          - 重复调用（10分）：无重复=10，每1次-2
          - 未上报（10分）：全部上报=10，每缺失1次-5
          - 懒惰部委（5分）：全部勤勉=5，每1个-1
          - 行为纪律（5分）：无可修复问题或全部自愈=5，每1项自愈缺失-2
          - Git监察（10分）：无异常=10，根据异常数量和严重度扣分（上限10）
        """
        now = datetime.now(timezone.utc)
        laziness = self.check_laziness()
        waste = self.check_token_waste()

        score = 100.0
        breakdown = {}

        # 1. 部委响应（35分）
        lazy_count = len(laziness.get("lazy_ministries", []))
        lazy_svc_count = sum(1 for s in laziness.get("systemd_services", {}).values() if not s.get("active"))
        response_deduction = min(35, (lazy_count + lazy_svc_count) * 8)
        score -= response_deduction
        breakdown["response"] = {"score": 35 - response_deduction, "max": 35, "deduction": response_deduction}

        # 2. Token偏差率（25分）
        comparisons = waste.get("comparisons", [])
        if comparisons:
            avg_ratio = sum(c["ratio"] for c in comparisons) / len(comparisons)
            deviation_deduction = min(25, max(0, int((avg_ratio - 1.0) / 0.2) * 5))
        else:
            avg_ratio = 1.0
            deviation_deduction = 0
        score -= deviation_deduction
        breakdown["token_deviation"] = {"score": 25 - deviation_deduction, "max": 25, "avg_ratio": round(avg_ratio, 2)}

        # 3. 重复调用（10分）— 从15分压缩
        dup_count = waste.get("duplicate_calls", 0)
        dup_deduction = min(10, dup_count * 2)
        score -= dup_deduction
        breakdown["duplicate_calls"] = {"score": 10 - dup_deduction, "max": 10, "count": dup_count}

        # 4. 未上报（10分）
        unreported = waste.get("unreported_gap", 0)
        unreported_deduction = min(10, unreported * 5)
        score -= unreported_deduction
        breakdown["unreported"] = {"score": 10 - unreported_deduction, "max": 10, "gap": unreported}

        # 5. 懒惰部委（5分）
        laziness_deduction = min(5, lazy_count + lazy_svc_count)
        score -= laziness_deduction
        breakdown["laziness"] = {"score": 5 - laziness_deduction, "max": 5, "lazy_count": lazy_count + lazy_svc_count}

        # 6. 行为纪律（5分）— 自愈缺失+白名单复发
        recurrence = self.check_recurrence()
        recurrence_deduction = min(2, recurrence.get("count", 0) * 1)
        discipline_deduction = min(5, self_heal_omissions * 2 + recurrence_deduction)
        score -= discipline_deduction
        breakdown["behavior_discipline"] = {
            "score": 5 - discipline_deduction,
            "max": 5,
            "self_heal_omissions": self_heal_omissions,
            "recurrence_count": recurrence.get("count", 0),
            "recurrences": recurrence.get("recurrences", []),
        }

        # 7. Git监察（10分）
        git_result = self.check_git_log()
        git_deduction = min(10, git_result.get("score_deduction", 0))
        score -= git_deduction
        breakdown["git_log"] = {
            "score": 10 - git_deduction,
            "max": 10,
            "commits_checked": git_result.get("total_commits_checked", 0),
            "anomalies_found": git_result.get("anomaly_count", 0),
            "triggered": git_result.get("triggered", False),
        }

        # ── 8-N. 可插拔可选规则 ──
        optional_rules = self._load_optional_rules()
        for rule_name, rule_cfg in optional_rules.get("rules", {}).items():
            if not rule_cfg.get("enabled", False):
                continue
            weight = rule_cfg.get("weight", 5)
            desc = rule_cfg.get("description", rule_name)

            # 内存压力规则
            if rule_name == "memory_pressure":
                try:
                    import psutil
                    avail_mb = psutil.virtual_memory().available / (1024 * 1024)
                except ImportError:
                    with open("/proc/meminfo", "r") as f:
                        for line in f:
                            if "MemAvailable" in line:
                                avail_mb = int(line.split()[1]) / 1024
                                break
                        else:
                            avail_mb = 9999
                threshold_mb = rule_cfg.get("threshold_mb_available", 500)
                if avail_mb < threshold_mb:
                    deduction = min(weight, int((threshold_mb - avail_mb) / 100) + 1)
                    score -= deduction
                    breakdown[rule_name] = {
                        "score": weight - deduction, "max": weight,
                        "available_mb": round(avail_mb, 0),
                        "threshold_mb": threshold_mb, "enabled": True,
                    }
                else:
                    breakdown[rule_name] = {
                        "score": weight, "max": weight,
                        "available_mb": round(avail_mb, 0), "enabled": True,
                    }

            # 磁盘压力规则
            elif rule_name == "disk_pressure":
                import shutil
                usage = shutil.disk_usage("/")
                pct = usage.used / usage.total * 100
                threshold_pct = rule_cfg.get("threshold_pct", 85)
                if pct > threshold_pct:
                    deduction = min(weight, int(pct - threshold_pct) + 1)
                    score -= deduction
                    breakdown[rule_name] = {
                        "score": weight - deduction, "max": weight,
                        "usage_pct": round(pct, 1), "threshold_pct": threshold_pct, "enabled": True,
                    }
                else:
                    breakdown[rule_name] = {
                        "score": weight, "max": weight, "usage_pct": round(pct, 1), "enabled": True,
                    }

            # CPU压力规则
            elif rule_name == "cpu_pressure":
                try:
                    load = os.getloadavg()[0]
                except Exception:
                    load = 0
                threshold_load = rule_cfg.get("threshold_load", 4.0)
                if load > threshold_load:
                    deduction = min(weight, int(load - threshold_load) + 1)
                    score -= deduction
                    breakdown[rule_name] = {
                        "score": weight - deduction, "max": weight,
                        "load_avg": round(load, 2), "threshold": threshold_load, "enabled": True,
                    }
                else:
                    breakdown[rule_name] = {
                        "score": weight, "max": weight, "load_avg": round(load, 2), "enabled": True,
                    }

        final_score = max(0, round(score))

        # 评级
        if final_score >= 90:
            grade = "🟢 卓越"
        elif final_score >= 70:
            grade = "🟡 良好"
        elif final_score >= 50:
            grade = "🟠 警戒"
        else:
            grade = "🔴 失序"

        return {
            "checked_at": now.isoformat(),
            "efficiency_score": final_score,
            "grade": grade,
            "breakdown": breakdown,
            "max_score": 100,
        }

    def cross_ministry_latency(self) -> Dict[str, Any]:
        """
        跨部协同延迟观察：记录从CC下达指令到六部全部完成的总耗时。

        通过分析北镇抚司 behavior.jsonl 中同一任务的事件时间戳计算。
        当前为观察项，暂不纳入效能评分权重。
        """
        now = datetime.now(timezone.utc)
        behavior_log = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "logs", "behavior.jsonl"
        )
        if not os.path.exists(behavior_log):
            return {"checked_at": now.isoformat(), "latency_ms": None, "message": "无行为日志"}

        # 读取今日事件，按任务分组计算首尾时间差
        today_prefix = now.strftime("%Y-%m-%d")
        events = []
        try:
            with open(behavior_log, "r") as f:
                for line in f:
                    try:
                        evt = json.loads(line.strip())
                        if evt.get("timestamp", "").startswith(today_prefix):
                            events.append(evt)
                    except json.JSONDecodeError:
                        pass
        except Exception as e:
            return {"checked_at": now.isoformat(), "error": str(e)}

        if len(events) < 2:
            return {
                "checked_at": now.isoformat(),
                "latency_ms": 0,
                "events_today": len(events),
                "message": "今日事件不足，无法计算跨部延迟",
            }

        # 按任务分组（从details.task提取）
        from collections import defaultdict
        tasks: Dict[str, List] = defaultdict(list)
        for e in events:
            task = e.get("details", {}).get("task", "unknown")
            tasks[task].append(e)

        latencies = {}
        for task, evts in tasks.items():
            if len(evts) >= 2:
                try:
                    t0 = datetime.fromisoformat(evts[0]["timestamp"])
                    t1 = datetime.fromisoformat(evts[-1]["timestamp"])
                    latency_ms = (t1 - t0).total_seconds() * 1000
                    latencies[task] = round(latency_ms, 0)
                except Exception:
                    pass

        overall_latency = max(latencies.values()) if latencies else 0

        return {
            "checked_at": now.isoformat(),
            "latency_ms": overall_latency,
            "latency_seconds": round(overall_latency / 1000, 1),
            "by_task": latencies,
            "total_events_today": len(events),
            "note": "观察项，暂不纳入效能评分权重。数据积累3个月后评估纳入。",
        }

    def check_recurrence(self) -> Dict[str, Any]:
        """
        白名单复核：检查 recurrence_whitelist.json 中的常见自愈项是否复发。

        返回复发项列表，每项扣行为纪律分1分。
        """
        now = datetime.now(timezone.utc)
        whitelist_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "recurrence_whitelist.json"
        )
        if not os.path.exists(whitelist_path):
            return {"checked_at": now.isoformat(), "recurrences": [], "count": 0}

        try:
            with open(whitelist_path, "r") as f:
                data = json.load(f)
        except Exception:
            return {"checked_at": now.isoformat(), "recurrences": [], "count": 0}

        recurrences = []
        for item in data.get("whitelist", []):
            check_cmd = item.get("check", "")
            item_id = item.get("id", "unknown")
            try:
                result = subprocess.run(
                    check_cmd, shell=True, capture_output=True, text=True, timeout=10
                )
                output = result.stdout.strip() + result.stderr.strip()
                # 简单判断：如果output非空且不含"clean"/"ok"/"0"
                if output and not any(w in output.lower() for w in ["clean", "ok", "0"]):
                    if "exists" in output.lower() or "missing" in output.lower() or output != "0":
                        recurrences.append({
                            "id": item_id,
                            "description": item.get("description", ""),
                            "check_output": output[:100],
                            "last_cleaned": item.get("last_cleaned", "unknown"),
                        })
                        # 更新复发计数
                        item["recurrence_count"] = item.get("recurrence_count", 0) + 1
            except Exception as e:
                logger.debug(f"白名单检查失败 [{item_id}]: {e}")

        # 保存更新后的计数
        try:
            with open(whitelist_path, "w") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

        return {
            "checked_at": now.isoformat(),
            "recurrences": recurrences,
            "count": len(recurrences),
            "triggered": len(recurrences) > 0,
        }

    def check_step_zero(self) -> Dict[str, Any]:
        """
        验证战后复盘第零步（自检先行）是否实际执行。
        每三次战役随机抽查一次。

        通过分析 behavior.jsonl 中是否包含自愈相关操作来判断。
        """
        now = datetime.now(timezone.utc)
        behavior_log = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "logs", "behavior.jsonl"
        )

        # 计数战役次数（简单启发式：按session_id分组）
        sessions = set()
        if os.path.exists(behavior_log):
            try:
                with open(behavior_log, "r") as f:
                    for line in f:
                        try:
                            evt = json.loads(line.strip())
                            sessions.add(evt.get("session_id", ""))
                        except json.JSONDecodeError:
                            pass
            except Exception:
                pass

        battle_count = len(sessions)
        should_check = battle_count % 3 == 0  # 每三次战役抽查一次

        if not should_check:
            return {
                "checked_at": now.isoformat(),
                "checked": False,
                "reason": f"第{battle_count}次战役，非抽查轮次（每3次一抽）",
                "next_check_at": f"第{battle_count + (3 - battle_count % 3)}次战役",
            }

        # 执行抽查：检查今日事件中是否有自愈操作
        today = now.strftime("%Y-%m-%d")
        self_heal_keywords = ["清理", "移除", "释放", "刷新快照", "自愈", "rm ", "ollama rm"]
        has_self_heal = False
        if os.path.exists(behavior_log):
            try:
                with open(behavior_log, "r") as f:
                    for line in f:
                        try:
                            evt = json.loads(line.strip())
                            if evt.get("timestamp", "").startswith(today):
                                action = evt.get("action", "") + json.dumps(evt.get("details", {}))
                                if any(kw in action for kw in self_heal_keywords):
                                    has_self_heal = True
                                    break
                        except json.JSONDecodeError:
                            pass
            except Exception:
                pass

        return {
            "checked_at": now.isoformat(),
            "checked": True,
            "battle_count": battle_count,
            "step_zero_executed": has_self_heal,
            "self_heal_omission": not has_self_heal,
        }

    def _load_optional_rules(self) -> Dict[str, Any]:
        """加载可插拔规则配置。"""
        optional_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "optional_rules.json"
        )
        if not os.path.exists(optional_path):
            return {"rules": {}}
        try:
            with open(optional_path, "r") as f:
                return json.load(f)
        except Exception:
            return {"rules": {}}

    # ── Git 监察 ────────────────────────────────────────────

    def check_git_log(self, repo_path: str = "/home/ubuntu/cc-project") -> Dict[str, Any]:
        """
        Git 日志监察：自动抽查本地 Git 日志，检测三类异常：

        1. **异常文件变更** — 修改 CLAUDE.md / .gitignore / 敏感配置 未在起居注中记录
        2. **密钥泄露** — 提交信息中含 API Key / Token / 密码等敏感数据
        3. **提交信息规范性** — Commit message 是否符合约定式提交格式

        返回:
          {
            "checked_at": str,
            "total_commits_checked": int,
            "anomalies": [...],  # 异常列表
            "score_deduction": int,  # 效能扣分（0-15）
            "triggered": bool,  # 是否触发异常
          }
        """
        now = datetime.now(timezone.utc)
        anomalies = []

        # ── 获取最近 20 条提交 ──
        try:
            result = subprocess.run(
                ["git", "-C", repo_path, "log", "--oneline", "--name-only",
                 "-20", "--pretty=format:COMMIT %h %s%n%BODY_END"],
                capture_output=True, text=True, timeout=15,
            )
            if result.returncode != 0:
                return {
                    "checked_at": now.isoformat(),
                    "error": f"git log 失败: {result.stderr[:200]}",
                    "anomalies": [],
                    "score_deduction": 0,
                    "triggered": False,
                }
            raw_log = result.stdout
        except Exception as e:
            return {
                "checked_at": now.isoformat(),
                "error": f"git 命令异常: {str(e)[:200]}",
                "anomalies": [],
                "score_deduction": 0,
                "triggered": False,
            }

        # ── 解析提交记录 ──
        commits = []
        current = None
        for line in raw_log.split("\n"):
            if line.startswith("COMMIT "):
                if current:
                    commits.append(current)
                parts = line[7:].split(" ", 1)
                current = {
                    "hash": parts[0],
                    "message": parts[1] if len(parts) > 1 else "",
                    "files": [],
                }
            elif line and current is not None and line != "BODY_END":
                current["files"].append(line.strip())

        if current:
            commits.append(current)

        # ── 1. 异常文件变更检测 ──
        SENSITIVE_FILES = {
            "CLAUDE.md": "核心规则文件",
            ".gitignore": "忽略规则变更",
            ".cc-env": "环境密钥文件",
            "settings.json": "Claude配置变更",
            "beizhenfusi/optional_rules.json": "北镇抚司规则配置",
            "beizhenfusi/recurrence_whitelist.json": "白名单复发追踪",
        }

        for c in commits:
            for f in c.get("files", []):
                for sensitive, desc in SENSITIVE_FILES.items():
                    if sensitive in f:
                        anomalies.append({
                            "type": "异常文件变更",
                            "severity": "🟡 WARNING",
                            "commit": c["hash"],
                            "file": f,
                            "description": f"修改{desc}({sensitive})，请确认已在起居注中记录变更",
                            "deduction": 2,
                        })

        # ── 2. 密钥泄露检测 ──
        SECRET_PATTERNS = [
            (r"sk-[a-zA-Z0-9]{20,}", "OpenAI API Key"),
            (r"ghp_[a-zA-Z0-9]{36}", "GitHub Personal Access Token"),
            (r"gho_[a-zA-Z0-9]{36}", "GitHub OAuth Token"),
            (r"JWT_SECRET\s*=\s*[\"'][^\"']{20,}[\"']", "JWT 密钥明文"),
            (r"password\s*=\s*[\"'][^\"']{6,}[\"']", "密码明文"),
            (r"DATABASE_URL\s*=\s*[\"'][^\"']+@[^\"']+[\"']", "数据库连接串"),
            (r"-----BEGIN (RSA|EC|DSA|OPENSSH) PRIVATE KEY-----", "SSH 私钥"),
        ]

        import re
        for c in commits:
            msg = c.get("message", "")
            for pattern, desc in SECRET_PATTERNS:
                if re.search(pattern, msg, re.IGNORECASE):
                    anomalies.append({
                        "type": "密钥泄露",
                        "severity": "🔴 CRITICAL",
                        "commit": c["hash"],
                        "matched": desc,
                        "description": f"提交信息中疑似包含{desc}，请立即检查并轮换密钥",
                        "deduction": 5,
                    })

        # ── 3. 提交信息规范性检测 ──
        CONVENTIONAL_PATTERN = re.compile(
            r"^(feat|fix|docs|style|refactor|test|chore|perf|build|ci|revert)"
            r"(\([^)]+\))?: .{1,72}$"
        )

        for c in commits:
            msg = c.get("message", "")
            # 跳过合并提交
            if msg.startswith("Merge") or msg.startswith("合并"):
                continue
            if not CONVENTIONAL_PATTERN.match(msg):
                anomalies.append({
                    "type": "提交信息不规范",
                    "severity": "🟡 WARNING",
                    "commit": c["hash"],
                    "message": msg[:80],
                    "description": (
                        "提交信息不符合约定式提交格式。"
                        "期望: <type>(<scope>): <subject>"
                    ),
                    "deduction": 1,
                })

        # ── 汇总 ──
        score_deduction = sum(a.get("deduction", 0) for a in anomalies)
        # 扣分上限 15 分
        score_deduction = min(15, score_deduction)

        triggered = len(anomalies) > 0

        result = {
            "checked_at": now.isoformat(),
            "total_commits_checked": len(commits),
            "anomalies": anomalies,
            "anomaly_count": len(anomalies),
            "score_deduction": score_deduction,
            "triggered": triggered,
        }

        # ── 异常时写入起居注 ──
        if triggered:
            self._write_git_anomaly_chronicle(result, now)

        return result

    def _write_git_anomaly_chronicle(self, git_result: Dict[str, Any], now: datetime):
        """向起居注写入 Git 异常条目。"""
        chronicles_dir = os.path.join(
            os.path.expanduser("~"), ".claude", "projects",
            "-home-ubuntu-cc-project", "memory", "chronicles",
        )
        os.makedirs(chronicles_dir, exist_ok=True)
        today_str = now.strftime("%Y-%m-%d")
        chronicles_file = os.path.join(chronicles_dir, f"{today_str}.jsonl")

        anomalies = git_result.get("anomalies", [])
        by_type = {}
        for a in anomalies:
            t = a.get("type", "unknown")
            by_type[t] = by_type.get(t, 0) + 1

        entry = {
            "timestamp": now.isoformat(),
            "session_fingerprint": f"bzfs-git-{now.strftime('%Y%m%d%H%M%S')}",
            "category": "Git监察",
            "summary": f"Git日志抽查发现 {len(anomalies)} 项异常: "
                       + ", ".join(f"{k}:{v}项" for k, v in by_type.items()),
            "details": {
                "commits_checked": git_result.get("total_commits_checked", 0),
                "score_deduction": git_result.get("score_deduction", 0),
                "anomalies": [
                    {
                        "type": a["type"],
                        "severity": a["severity"],
                        "commit": a["commit"],
                        "description": a["description"],
                    }
                    for a in anomalies
                ],
            },
        }
        try:
            with open(chronicles_file, "a") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            logger.warning(f"⚠️ Git监察异常已写入起居注: {chronicles_file}")
        except Exception as e:
            logger.error(f"Git监察起居注写入失败: {e}")

    # ── 完整审计（含 Git 监察）────────────────────────────

    def full_audit(self) -> Dict[str, Any]:
        """一次执行全部效能检查（含 Git 监察）。"""
        return {
            "laziness": self.check_laziness(),
            "token_waste": self.check_token_waste(),
            "spot_check": self.random_spot_check(),
            "cross_ministry_latency": self.cross_ministry_latency(),
            "recurrence": self.check_recurrence(),
            "step_zero": self.check_step_zero(),
            "git_log": self.check_git_log(),
            "efficiency": self.efficiency_score(),
        }


# ── CLI 自检 ──────────────────────────────────────────────────

if __name__ == "__main__":
    print("北镇抚司 · 效能监察自检")
    print("=" * 50)

    monitor = MinistryMonitor()

    print("\n📡 尸位素餐检查...")
    laziness = monitor.check_laziness()
    print(f"  空闲评分: {laziness['idle_score']}")
    print(f"  惰政部委: {laziness['lazy_ministries'] or '无'}")
    for name, info in laziness["ministries"].items():
        ms = info.get("response_ms")
        rt = f"{ms:.0f}ms" if ms else "N/A"
        print(f"  {name:15s} {info['status']:12s} {rt}")

    print("\n💰 粮草贪墨检查...")
    waste = monitor.check_token_waste()
    print(f"  贪墨检出: {waste['waste_detected']}")
    if waste.get("comparisons"):
        for c in waste["comparisons"]:
            flag = "⚠️" if c["exceeded"] else "✅"
            print(f"  {flag} {c['task']}: 预估{c['estimated_tokens']} → 实际{c['actual_tokens']} ({c['ratio']}x)")
    if waste.get("waste_details"):
        for d in waste["waste_details"]:
            print(f"  ⚠️ {d}")

    print("\n✅ 效能监察自检完成")
