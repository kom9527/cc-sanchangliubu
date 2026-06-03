"""
工部 · 匠作监
=============
轻量编码辅助模块 — 基于本地 Ollama qwen2.5:0.5b。
接收 CC 委派的编码任务，调用 Ollama 生成代码，返回产出。
无需 Docker、无需 IDE、纯 CLI。

用法:
  from craft import Artisan
  artisan = Artisan()
  result = artisan.craft("生成一个 Flask 健康检查接口")
  print(result["code"])

CLI 自检:
  python3 craft.py

委派流程:
  CC 委派任务 → Artisan.craft() → Ollama qwen2.5:0.5b 生成 → 返回产出 → CC 审核验收
"""

import os
import sys
import json
import time
import logging
from typing import Optional, Dict, Any

import requests

# ── 配置 ──────────────────────────────────────────────────────

OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_CHAT_MODEL = "qwen2.5:1.5b"
OLLAMA_GENERATE_URL = f"{OLLAMA_BASE_URL}/api/generate"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ministry-of-works")


# ═══════════════════════════════════════════════════════════════
# 工部 · 匠作监
# ═══════════════════════════════════════════════════════════════

class Artisan:
    """匠作监 — 接收编码委派，调用本地 LLM 生成代码。"""

    def __init__(self, model: str = OLLAMA_CHAT_MODEL):
        self.model = model
        self._verify_ollama()
        self.tasks_completed = 0
        logger.info(f"匠作监就绪 (model={self.model})")

    def _verify_ollama(self):
        """验证 Ollama 服务可用。"""
        try:
            resp = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=10)
            resp.raise_for_status()
            models = [m["name"] for m in resp.json().get("models", [])]
            if not any(self.model in m for m in models):
                logger.warning(f"模型 {self.model} 未在 Ollama 中找到，将尝试按需加载")
        except requests.ConnectionError:
            raise RuntimeError(
                f"Ollama 服务不可用 ({OLLAMA_BASE_URL})。请先启动: sudo systemctl start ollama"
            )

    # ── 核心 API ──────────────────────────────────────────

    def craft(
        self,
        task: str,
        language: str = "python",
        context: Optional[str] = None,
        max_tokens: int = 2048,
        temperature: float = 0.3,
    ) -> Dict[str, Any]:
        """
        执行一次编码委派任务。

        参数:
          task: 编码任务描述
          language: 目标编程语言
          context: 额外上下文
          max_tokens: 最大生成 token 数
          temperature: 创造性温度

        返回:
          {
            "status": "ok" | "error",
            "code": str, "language": str, "task": str,
            "model": str, "tokens_generated": int,
            "duration_ms": float, "output_file": str | None,
          }
        """
        start = time.monotonic()
        prompt = self._build_prompt(task, language, context)

        try:
            resp = requests.post(
                OLLAMA_GENERATE_URL,
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "num_predict": max_tokens,
                        "temperature": temperature,
                    },
                },
                timeout=300,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            logger.error(f"Ollama 生成失败: {e}")
            return {
                "status": "error",
                "error": str(e),
                "task": task,
                "model": self.model,
            }

        raw_output = data.get("response", "").strip()
        code = self._extract_code(raw_output, language)

        duration_ms = (time.monotonic() - start) * 1000
        tokens_generated = data.get("eval_count", 0)

        # 保存产出到文件
        output_file = self._save_output(task, code, language)

        self.tasks_completed += 1
        logger.info(
            f"委派完成: '{task[:50]}...' -> {len(code)} chars, "
            f"{tokens_generated} tokens, {duration_ms:.0f}ms"
        )

        return {
            "status": "ok",
            "code": code,
            "language": language,
            "task": task,
            "model": self.model,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "tokens_generated": tokens_generated,
            "duration_ms": round(duration_ms, 2),
            "output_file": output_file,
            "raw_response": raw_output[:500] if len(raw_output) > len(code) + 50 else None,
        }

    def _build_prompt(self, task: str, language: str, context: Optional[str]) -> str:
        """构造编码提示词。"""
        parts = [
            f"You are an expert {language} developer. Write clean, production-ready code.",
            "",
            f"Task: {task}",
            "",
            "Requirements:",
            "- Use proper error handling",
            "- Add type hints (if applicable)",
            "- Include brief docstrings",
            "- Output ONLY the code, no explanations",
            "- Wrap code in ``` markers",
        ]
        if context:
            parts.insert(2, f"Context:\n```{language}\n{context}\n```")
        return "\n".join(parts)

    def _extract_code(self, raw: str, language: str) -> str:
        """从 LLM 输出中提取代码块。"""
        markers = [f"```{language}", "```python", "```"]
        for marker in markers:
            if marker in raw:
                start_idx = raw.find(marker) + len(marker)
                end_idx = raw.find("```", start_idx)
                if end_idx > start_idx:
                    return raw[start_idx:end_idx].strip()
        return raw

    def _save_output(self, task: str, code: str, language: str) -> Optional[str]:
        """保存产出到文件。"""
        try:
            safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in task[:30])
            timestamp = time.strftime("%Y%m%d-%H%M%S")
            ext_map = {
                "python": ".py", "javascript": ".js", "typescript": ".ts",
                "bash": ".sh", "go": ".go", "rust": ".rs",
            }
            ext = ext_map.get(language, f".{language}")
            filename = f"{timestamp}_{safe_name}{ext}"
            filepath = os.path.join(OUTPUT_DIR, filename)
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(code)
            return filepath
        except Exception as e:
            logger.warning(f"产出保存失败: {e}")
            return None

    # ── 查询 API ──────────────────────────────────────────

    def list_outputs(self) -> list:
        """列出所有产出文件。"""
        if not os.path.exists(OUTPUT_DIR):
            return []
        files = sorted(os.listdir(OUTPUT_DIR), reverse=True)
        return [
            {
                "name": f,
                "path": os.path.join(OUTPUT_DIR, f),
                "size": os.path.getsize(os.path.join(OUTPUT_DIR, f)),
            }
            for f in files
        ]

    def status(self) -> Dict[str, Any]:
        """返回工部状态。"""
        return {
            "service": "ministry-of-works",
            "model": self.model,
            "ollama_url": OLLAMA_BASE_URL,
            "tasks_completed": self.tasks_completed,
            "outputs_count": len(self.list_outputs()),
            "output_dir": OUTPUT_DIR,
        }


# ── 单例 ──────────────────────────────────────────────────────

_artisan: Optional[Artisan] = None


def get_artisan() -> Artisan:
    """获取匠作监单例。"""
    global _artisan
    if _artisan is None:
        _artisan = Artisan()
    return _artisan


# ── CLI 自检入口 ──────────────────────────────────────────────

if __name__ == "__main__":
    print("工部 · 匠作监 自检")
    print("=" * 50)

    artisan = Artisan()
    print(f"模型: {artisan.model}")
    print(f"Ollama: {OLLAMA_BASE_URL}")

    # 自检任务：生成 Flask 健康检查接口
    print("\n🔨 委派任务: 生成 Flask 健康检查接口...")
    print("   (qwen2.5:0.5b 生成中, 请耐心等待...)")

    result = artisan.craft(
        task="Generate a Flask health check endpoint at /health that returns JSON {'status':'ok','service':'craft-demo'}",
        language="python",
        max_tokens=1024,
        temperature=0.2,
    )

    if result["status"] == "ok":
        print(f"\n✅ 生成成功!")
        print(f"   耗时: {result['duration_ms']:.0f}ms")
        print(f"   Tokens: {result['tokens_generated']}")
        print(f"   代码长度: {len(result['code'])} 字符")
        print(f"   产出文件: {result['output_file']}")
        print(f"\n{'─'*50}")
        print("📄 生成代码:")
        print(result["code"])
        print(f"{'─'*50}")
    else:
        print(f"\n❌ 生成失败: {result.get('error', 'unknown')}")

    print(f"\n📊 工部状态: {json.dumps(artisan.status(), ensure_ascii=False, indent=2)}")
    print("\n✅ 匠作监自检完成")
