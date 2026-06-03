"""
兵部 · 配置
-----------
MCP 工具服务配置。
"""

import os

# 封地路径
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# MCP 服务名称
MCP_SERVER_NAME = "cc-ministry-of-war"

# 吏部记忆服务路径（用于 MemorySearchTool）
PERSONNEL_PATH = os.path.join(
    os.path.dirname(BASE_DIR), "ministry-of-personnel"
)

# 工具白名单
ALLOWED_PATHS = [
    "/home/ubuntu/cc-project/",
    "/tmp/",
]

# 禁用的危险命令模式
BLOCKED_COMMANDS = [
    "rm -rf /",
    "mkfs.",
    "dd if=",
    ":(){ :|:& };:",  # fork bomb
    "shutdown",
    "reboot",
    "chmod 777 /",
]
