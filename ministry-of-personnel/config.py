"""
吏部 · Mem0 配置
---------------
使用 Ollama 本地 LLM + 本地嵌入 + Qdrant 向量存储。
完全自托管，无需外部 API。

依赖：
  - Ollama (ollama serve)
  - bge-m3 (嵌入模型, ollama pull bge-m3) — 1024维，中文显著优于 nomic-embed-text
  - qwen2.5:0.5b (LLM 模型, ollama pull qwen2.5:0.5b)

升级记录：
  2026-06-01: nomic-embed-text (768维) → bge-m3 (1024维)，解决中文语义搜索精度问题
"""

import os

# 封地路径
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
QDRANT_PATH = os.path.join(BASE_DIR, "data", "qdrant")
os.makedirs(os.path.join(BASE_DIR, "data"), exist_ok=True)

# Ollama 服务地址
OLLAMA_BASE_URL = "http://localhost:11434"

# 嵌入模型配置（bge-m3 — BAAI 多语言嵌入，1024维，中文优秀）
OLLAMA_EMBED_MODEL = "bge-m3"
OLLAMA_EMBED_DIMS = 1024
OLLAMA_EMBED_URL = f"{OLLAMA_BASE_URL}/api/embed"

# Mem0 配置 — 完全自托管
MEM0_CONFIG = {
    "vector_store": {
        "provider": "qdrant",
        "config": {
            "collection_name": "cc_memories",
            "path": QDRANT_PATH,
            "embedding_model_dims": 1024,  # bge-m3 = 1024 dims
        },
    },
    "embedder": {
        "provider": "ollama",
        "config": {
            "model": "bge-m3",
            "ollama_base_url": OLLAMA_BASE_URL,
            "embedding_dims": 1024,
        },
    },
    "llm": {
        "provider": "ollama",
        "config": {
            "model": "qwen2.5:0.5b",
            "ollama_base_url": OLLAMA_BASE_URL,
        },
    },
    "history_db": {
        "provider": "sqlite",
        "config": {
            "path": os.path.join(BASE_DIR, "data", "history.db"),
        },
    },
}

# 核心记忆用户 ID（主公的记忆空间）
CORE_USER_ID = "lord-cc"

# 记忆类别
MEMORY_CATEGORIES = [
    "identity",      # 身份定义
    "model",         # 模型配置
    "database",      # 数据库
    "rules",         # 铁律准则
    "territory",     # 封地信息
    "experience",    # 经验教训
    "modes",         # 模式（将在外/休眠）
]
