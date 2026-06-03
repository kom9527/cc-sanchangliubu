"""
刑部 · OpenTelemetry LLM 审计追踪
----------------------------------
基于 OTel GenAI Semantic Conventions v1.37.0+：
  - gen_ai.span.kind: LLM / TOOL / EMBEDDING / CHAIN
  - gen_ai.system, gen_ai.request.model, gen_ai.usage.*
  - 自动联动户部 record_usage API

用法：
  from ministry_of_justice.tracer import LLMTracer
  tracer = LLMTracer()

  with tracer.trace_llm(model="deepseek-v4-pro", task_label="chat") as span:
      # ... LLM 调用 ...
      span.set_tokens(input=1500, output=800)
      span.set_finish_reason("stop")
"""

import time
import json
import os
import logging
import functools
import threading
from contextlib import contextmanager
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from datetime import datetime, timezone

import requests

from config import (
    REVENUE_API_URL,
    OTEL_ENABLED,
    SPAN_STORE_PATH,
    LLM_SYSTEM,
    CURRENT_MODEL,
    OTLP_ENDPOINT,
    OTLP_ENABLED,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ministry-of-justice")

# ── OTLP 导出（可选）──────────────────────────────────────────
_otlp_span_exporter = None
_otlp_tracer_provider = None

if OTLP_ENABLED:
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource

        _resource = Resource(attributes={
            "service.name": "cc-ministry-of-justice",
            "service.version": "1.0.0",
            "gen_ai.system": LLM_SYSTEM,
        })
        _otlp_exporter = OTLPSpanExporter(endpoint=OTLP_ENDPOINT)
        _otlp_tracer_provider = TracerProvider(resource=_resource)
        _otlp_tracer_provider.add_span_processor(BatchSpanProcessor(_otlp_exporter))
        trace.set_tracer_provider(_otlp_tracer_provider)
        _otlp_tracer = trace.get_tracer("cc-llm-tracer")

        logger.info(f"OTLP 导出已启用 → {OTLP_ENDPOINT}")
    except ImportError:
        logger.warning("OTLP 导出器未安装，仅本地 JSONL 记录")
    except Exception as e:
        logger.warning(f"OTLP 初始化失败 ({e})，降级为 JSONL 模式")


# ── Span 数据模型 ────────────────────────────────────────────

@dataclass
class LLMSpan:
    """符合 OTel GenAI semconv 的 LLM 调用 Span。"""

    span_id: str
    trace_id: str
    span_kind: str = "LLM"  # gen_ai.span.kind
    system: str = LLM_SYSTEM  # gen_ai.system (e.g., "deepseek")
    model: str = CURRENT_MODEL  # gen_ai.request.model
    operation: str = "chat"  # gen_ai.operation.name

    # 计时
    start_time: str = ""
    end_time: str = ""
    duration_ms: float = 0.0

    # Token 用量 (gen_ai.usage.*)
    input_tokens: int = 0
    output_tokens: int = 0

    # 响应
    finish_reason: str = ""  # gen_ai.response.finish_reasons

    # 任务标签
    task_label: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    # 状态
    status: str = "ok"
    error_message: str = ""

    # 内部计时（不序列化）
    _start_wall: float = field(default=0.0, repr=False)

    def set_tokens(self, input: int = 0, output: int = 0):
        """设置 Token 用量。"""
        if input:
            self.input_tokens = input
        if output:
            self.output_tokens = output

    def set_finish_reason(self, reason: str):
        """设置完成原因 (stop/length/tool_calls/error)。"""
        self.finish_reason = reason

    def to_otel_dict(self) -> Dict[str, Any]:
        """转换为 OTel 兼容的属性字典。"""
        return {
            "gen_ai.span.kind": self.span_kind,
            "gen_ai.system": self.system,
            "gen_ai.request.model": self.model,
            "gen_ai.operation.name": self.operation,
            "gen_ai.usage.input_tokens": self.input_tokens,
            "gen_ai.usage.output_tokens": self.output_tokens,
            "gen_ai.response.finish_reasons": self.finish_reason,
            "gen_ai.response.duration_ms": round(self.duration_ms, 2),
            "cc.task_label": self.task_label,
            "cc.span_id": self.span_id,
            "cc.trace_id": self.trace_id,
        }

    def to_dict(self) -> Dict[str, Any]:
        """完整 Span 字典（含时间戳和元数据）。"""
        return {
            **self.to_otel_dict(),
            "span_id": self.span_id,
            "trace_id": self.trace_id,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "status": self.status,
            "error_message": self.error_message,
            "metadata": self.metadata,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


# ── 刑部尚书 ──────────────────────────────────────────────────

class LLMTracer:
    """刑部尚书 — 审计每次 LLM 调用，联动户部记录费用。"""

    def __init__(self):
        self._counter = 0
        self._lock = threading.Lock()
        self._active_spans: Dict[str, LLMSpan] = {}
        logger.info(f"刑部就绪 (OTel GenAI semconv, 户部联动: {REVENUE_API_URL})")

    def _next_id(self, prefix: str = "span") -> str:
        with self._lock:
            self._counter += 1
            ts = int(time.time() * 1000)
            return f"{prefix}-{ts}-{self._counter:04d}"

    # ── Context Manager API ──────────────────────────────

    @contextmanager
    def trace_llm(
        self,
        model: str = CURRENT_MODEL,
        task_label: str = "",
        operation: str = "chat",
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """
        追踪一次 LLM 调用。

        with tracer.trace_llm(model="deepseek-v4-pro", task_label="chat") as span:
            # LLM 调用 ...
            span.set_tokens(input=1500, output=800)
            span.set_finish_reason("stop")
        """
        span = LLMSpan(
            span_id=self._next_id("llm"),
            trace_id=self._next_id("trace"),
            system=LLM_SYSTEM,
            model=model,
            operation=operation,
            task_label=task_label,
            metadata=metadata or {},
            start_time=datetime.now(timezone.utc).isoformat(),
        )
        span._start_wall = time.monotonic()

        try:
            yield span
            span.status = "ok"
        except Exception as e:
            span.status = "error"
            span.error_message = str(e)
            logger.error(f"LLM Span 异常: {span.span_id} — {e}")
            raise
        finally:
            span.end_time = datetime.now(timezone.utc).isoformat()
            span.duration_ms = (time.monotonic() - span._start_wall) * 1000
            self._persist(span)
            self._report_to_revenue(span)

    # ── 装饰器 API ───────────────────────────────────────

    def trace(self, model: str = CURRENT_MODEL, task_label: str = ""):
        """装饰器：自动追踪被装饰函数的 LLM 调用。"""

        def decorator(func):
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                with self.trace_llm(
                    model=model,
                    task_label=task_label or func.__name__,
                    operation="chat",
                ) as span:
                    result = func(*args, **kwargs)
                    # 尝试从返回值提取 token 信息
                    if isinstance(result, dict):
                        if "tokens_in" in result:
                            span.input_tokens = result["tokens_in"]
                        if "tokens_out" in result:
                            span.output_tokens = result["tokens_out"]
                        if "usage" in result:
                            usage = result["usage"]
                            span.input_tokens = usage.get("input_tokens", 0)
                            span.output_tokens = usage.get("output_tokens", 0)
                    return result

            return wrapper

        return decorator

    # ── 内部方法 ─────────────────────────────────────────

    def _persist(self, span: LLMSpan):
        """持久化 Span 到本地 JSONL + OTLP 导出。"""
        if not OTEL_ENABLED:
            return
        try:
            # ── 本地 JSONL ──
            record = span.to_dict()
            filepath = SPAN_STORE_PATH
            with open(filepath, "a") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
            logger.debug(f"Span 已记录: {span.span_id} ({span.duration_ms:.0f}ms)")

            # ── OTLP 导出 ──
            if OTLP_ENABLED and _otlp_tracer_provider is not None:
                try:
                    otel_span = _otlp_tracer.start_span(
                        name=f"gen_ai.{span.operation}",
                        attributes=span.to_otel_dict(),
                    )
                    otel_span.set_status(
                        trace.StatusCode.OK if span.status == "ok"
                        else trace.StatusCode.ERROR
                    )
                    otel_span.end()
                except Exception as e:
                    logger.debug(f"OTLP 导出跳过: {e}")
        except Exception as e:
            logger.warning(f"Span 持久化失败: {e}")

    def _report_to_revenue(self, span: LLMSpan):
        """联动户部：上报 Token 消耗。"""
        if span.input_tokens == 0 and span.output_tokens == 0:
            return  # 无 token 数据，跳过
        try:
            resp = requests.post(
                f"{REVENUE_API_URL}/record",
                json={
                    "model": span.model,
                    "tokens_in": span.input_tokens,
                    "tokens_out": span.output_tokens,
                    "task_label": span.task_label or span.operation,
                    "metadata": {
                        "span_id": span.span_id,
                        "trace_id": span.trace_id,
                        "duration_ms": round(span.duration_ms, 2),
                    },
                },
                timeout=5,
            )
            if resp.status_code == 201:
                logger.debug(f"户部联动: {span.span_id} → ${span.input_tokens}+{span.output_tokens} tokens")
        except Exception as e:
            logger.warning(f"户部联动失败: {e}")

    # ── 查询 API ─────────────────────────────────────────

    def get_spans(
        self, limit: int = 100, model: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """查询最近的 Span 记录。"""
        if not os.path.exists(SPAN_STORE_PATH):
            return []
        spans = []
        with open(SPAN_STORE_PATH, "r") as f:
            for line in f:
                spans.append(json.loads(line.strip()))
        # 倒序（最新在前）
        spans.reverse()
        if model:
            spans = [
                s
                for s in spans
                if s.get("gen_ai.request.model", "").startswith(model)
            ]
        return spans[:limit]

    def get_summary(self) -> Dict[str, Any]:
        """获取追踪汇总统计。"""
        spans = self.get_spans(limit=10000)
        total = len(spans)
        total_tokens_in = sum(s.get("gen_ai.usage.input_tokens", 0) for s in spans)
        total_tokens_out = sum(s.get("gen_ai.usage.output_tokens", 0) for s in spans)
        total_duration_ms = sum(s.get("gen_ai.response.duration_ms", 0) for s in spans)
        errors = sum(1 for s in spans if s.get("status") == "error")

        by_model = {}
        for s in spans:
            m = s.get("gen_ai.request.model", "unknown")
            if m not in by_model:
                by_model[m] = 0
            by_model[m] += 1

        return {
            "total_spans": total,
            "total_errors": errors,
            "total_tokens_in": total_tokens_in,
            "total_tokens_out": total_tokens_out,
            "total_duration_ms": round(total_duration_ms, 2),
            "by_model": by_model,
        }


# ── 单例 ──────────────────────────────────────────────────────

_tracer: Optional[LLMTracer] = None


def get_tracer() -> LLMTracer:
    """获取刑部单例。"""
    global _tracer
    if _tracer is None:
        _tracer = LLMTracer()
    return _tracer


# ── 便捷函数 ──────────────────────────────────────────────────

def trace_llm_call(
    model: str = CURRENT_MODEL,
    task_label: str = "",
    tokens_in: int = 0,
    tokens_out: int = 0,
    duration_ms: float = 0,
    finish_reason: str = "stop",
    metadata: Optional[Dict[str, Any]] = None,
) -> LLMSpan:
    """
    快速记录一次 LLM 调用（非 context manager，适合事后记录）。

    返回: LLMSpan
    """
    tracer = get_tracer()
    span = LLMSpan(
        span_id=tracer._next_id("llm"),
        trace_id=tracer._next_id("trace"),
        model=model,
        task_label=task_label,
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        duration_ms=duration_ms,
        finish_reason=finish_reason,
        metadata=metadata or {},
        start_time=datetime.now(timezone.utc).isoformat(),
        end_time=datetime.now(timezone.utc).isoformat(),
    )
    tracer._persist(span)
    tracer._report_to_revenue(span)
    return span


# ── 自检入口 ──────────────────────────────────────────────────

if __name__ == "__main__":
    import os

    print("刑部自检")
    print("=" * 40)

    tracer = LLMTracer()
    print(f"户部联动: {REVENUE_API_URL}")
    print(f"Span 存储: {SPAN_STORE_PATH}")

    # 测试 context manager
    print("\n📝 测试 trace_llm context manager...")
    with tracer.trace_llm(
        model="deepseek-v4-pro", task_label="self_test"
    ) as span:
        time.sleep(0.1)  # 模拟 LLM 调用
        span.set_tokens(input=1500, output=800)
        span.set_finish_reason("stop")

    # 测试便捷函数
    print("📝 测试 trace_llm_call...")
    trace_llm_call(
        model="deepseek-v4-pro",
        task_label="self_test_quick",
        tokens_in=500,
        tokens_out=200,
        duration_ms=1234.5,
    )

    # 查询
    summary = tracer.get_summary()
    print(f"\n📊 追踪汇总:")
    print(f"  总 Spans: {summary['total_spans']}")
    print(f"  总 tokens_in: {summary['total_tokens_in']}")
    print(f"  总 tokens_out: {summary['total_tokens_out']}")
    print(f"  按模型: {summary['by_model']}")

    print("\n✅ 刑部自检完成")
