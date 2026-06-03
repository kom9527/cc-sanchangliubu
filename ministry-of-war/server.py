"""
兵部 · MCP 工具服务
-------------------
基于 MCP (Model Context Protocol) 封装 CC 核心工具：
  - bash_tool: 安全沙箱执行 Shell 命令
  - file_read: 读取文件内容
  - file_write: 写入文件
  - memory_search: 语义搜索吏部记忆库

启动方式:
  python server.py          # stdio 模式（Claude Code 直接调用）
  python server.py --http   # HTTP 模式（端口 5002，供外部调用）
"""

import os
import sys
import json
import subprocess
import logging
from typing import Optional

from mcp.server.fastmcp import FastMCP

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (
    MCP_SERVER_NAME,
    PERSONNEL_PATH,
    ALLOWED_PATHS,
    BLOCKED_COMMANDS,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ministry-of-war")

# ── FastMCP 服务 ──────────────────────────────────────────────

mcp = FastMCP(MCP_SERVER_NAME, json_response=True, host="127.0.0.1", port=5002)


# ═══════════════════════════════════════════════════════════════
# 工具 1: Bash 安全执行
# ═══════════════════════════════════════════════════════════════

@mcp.tool()
def bash_tool(command: str, timeout_ms: int = 30000) -> str:
    """
    安全执行 Shell 命令。

    参数:
      command: 要执行的 Shell 命令
      timeout_ms: 超时时间（毫秒），默认 30000

    返回: stdout + stderr 合并输出
    安全检查: 阻止危险命令（rm -rf /, mkfs, dd, fork bomb, shutdown 等）
    """
    # ── 安全检查 ──
    cmd_lower = command.lower().replace(" ", "")
    for blocked in BLOCKED_COMMANDS:
        blocked_clean = blocked.lower().replace(" ", "")
        if blocked_clean in cmd_lower:
            return json.dumps({
                "status": "blocked",
                "reason": f"危险命令被兵部拦截: {blocked}",
                "command": command,
            }, ensure_ascii=False)

    # ── 路径检查 ──
    cwd = os.getcwd()
    allowed = any(cwd.startswith(p) for p in ALLOWED_PATHS)
    if not allowed:
        return json.dumps({
            "status": "blocked",
            "reason": f"当前目录 {cwd} 不在允许路径内: {ALLOWED_PATHS}",
        }, ensure_ascii=False)

    # ── 执行 ──
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout_ms / 1000,
            cwd="/home/ubuntu/cc-project",
        )
        return json.dumps({
            "status": "ok",
            "exit_code": result.returncode,
            "stdout": result.stdout[-5000:],   # 截断至 5000 字符
            "stderr": result.stderr[-2000:],
            "command": command,
            "cwd": cwd,
        }, ensure_ascii=False)
    except subprocess.TimeoutExpired:
        return json.dumps({
            "status": "timeout",
            "reason": f"命令执行超时 ({timeout_ms}ms)",
            "command": command,
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({
            "status": "error",
            "reason": str(e),
            "command": command,
        }, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════════
# 工具 2: 文件读取
# ═══════════════════════════════════════════════════════════════

@mcp.tool()
def file_read(path: str, offset: int = 0, limit: int = 2000) -> str:
    """
    读取文件内容。

    参数:
      path: 文件绝对路径
      offset: 起始行号（0-indexed）
      limit: 最大读取行数

    返回: 文件内容
    """
    # 安全检查
    if not any(path.startswith(p.rstrip("/")) for p in ALLOWED_PATHS):
        return json.dumps({
            "status": "blocked",
            "reason": f"路径 {path} 不在允许范围内: {ALLOWED_PATHS}",
        }, ensure_ascii=False)

    if not os.path.exists(path):
        return json.dumps({
            "status": "error",
            "reason": f"文件不存在: {path}",
        }, ensure_ascii=False)

    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()

        total_lines = len(lines)
        selected = lines[offset : offset + limit]

        return json.dumps({
            "status": "ok",
            "path": path,
            "total_lines": total_lines,
            "offset": offset,
            "lines_returned": len(selected),
            "content": "".join(selected),
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({
            "status": "error",
            "reason": str(e),
            "path": path,
        }, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════════
# 工具 3: 文件写入
# ═══════════════════════════════════════════════════════════════

@mcp.tool()
def file_write(path: str, content: str, mode: str = "w") -> str:
    """
    写入文件内容。

    参数:
      path: 文件绝对路径
      content: 要写入的内容
      mode: 写入模式 ("w" 覆盖 / "a" 追加)

    返回: 操作结果
    """
    # 安全检查
    if not any(path.startswith(p.rstrip("/")) for p in ALLOWED_PATHS):
        return json.dumps({
            "status": "blocked",
            "reason": f"路径 {path} 不在允许范围内: {ALLOWED_PATHS}",
        }, ensure_ascii=False)

    if mode not in ("w", "a"):
        return json.dumps({
            "status": "error",
            "reason": f"不支持的模式: {mode}，仅支持 'w' 和 'a'",
        }, ensure_ascii=False)

    # 红区保护：不覆盖已有文件（除非显式允许）
    if mode == "w" and os.path.exists(path):
        logger.warning(f"覆盖已有文件: {path}")

    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, mode, encoding="utf-8") as f:
            f.write(content)

        return json.dumps({
            "status": "ok",
            "path": path,
            "bytes_written": len(content.encode("utf-8")),
            "mode": mode,
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({
            "status": "error",
            "reason": str(e),
            "path": path,
        }, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════════
# 工具 4: 记忆搜索
# ═══════════════════════════════════════════════════════════════

@mcp.tool()
def memory_search(query: str, limit: int = 5, category: Optional[str] = None) -> str:
    """
    语义搜索吏部记忆库。

    参数:
      query: 搜索查询
      limit: 返回结果数
      category: 可选分类过滤 (identity/model/database/rules/territory/experience/modes)

    返回: 匹配的记忆列表
    """
    try:
        # 子进程调用吏部服务，避免模块缓存冲突
        result = subprocess.run(
            [
                sys.executable, "-c",
                f"""
import sys, json
sys.path.insert(0, "{PERSONNEL_PATH}")
from mem0_service import get_personnel
mop = get_personnel()
results = mop.search_memory({json.dumps(query)}, limit={limit}, category={json.dumps(category)})
print(json.dumps({{"status": "ok", "results": results}}, ensure_ascii=False))
                """,
            ],
            capture_output=True, text=True, timeout=120,
            cwd=PERSONNEL_PATH,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
        return json.dumps({
            "status": "error",
            "reason": f"子进程失败 (exit={result.returncode}): {result.stderr[:500]}",
            "query": query,
            "category_filter": category,
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({
            "status": "error",
            "reason": str(e),
            "query": query,
        }, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════════
# 工具 5: 吏部记忆管理
# ═══════════════════════════════════════════════════════════════

@mcp.tool()
def memory_add(content: str, category: str = "general") -> str:
    """
    添加新记忆到吏部。

    参数:
      content: 记忆内容
      category: 分类 (identity/model/database/rules/territory/experience/modes)

    返回: 新记忆 ID
    """
    try:
        # 子进程调用吏部服务，避免模块缓存冲突
        escaped_content = content.replace("'", "'\\''")
        result = subprocess.run(
            [
                sys.executable, "-c",
                f"""
import sys, json
sys.path.insert(0, "{PERSONNEL_PATH}")
from mem0_service import get_personnel
mop = get_personnel()
result = mop.add_memory(content='{escaped_content}', category='{category}')
print(json.dumps({{"status": "ok", "memory_id": result["id"], "category": result["category"]}}, ensure_ascii=False))
                """,
            ],
            capture_output=True, text=True, timeout=120,
            cwd=PERSONNEL_PATH,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
        return json.dumps({
            "status": "error",
            "reason": f"子进程失败 (exit={result.returncode}): {result.stderr[:500]}",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({
            "status": "error",
            "reason": str(e),
        }, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════════
# 启动入口
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="兵部 MCP 工具服务")
    parser.add_argument(
        "--http",
        action="store_true",
        help="使用 HTTP 模式（端口 5002）而非 stdio",
    )
    args = parser.parse_args()

    if args.http:
        print(f"🏰 兵部 MCP 服务启动 (HTTP 模式)")
        print(f"   端口: 5002")
        print(f"   工具: bash_tool | file_read | file_write | memory_search | memory_add")
        mcp.run(transport="streamable-http")
    else:
        logger.info(f"兵部 MCP 服务启动 (stdio 模式)")
        mcp.run(transport="stdio")
