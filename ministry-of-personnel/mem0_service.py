"""
吏部 · 记忆服务
----------------
基于 Qdrant 向量数据库 + Ollama 本地嵌入 (bge-m3)。
完全自托管，无需外部网络。

架构：
  Ollama bge-m3 → 1024维嵌入向量 → Qdrant 持久化存储
  增/删/查/改 + 语义搜索 + 分类过滤

升级记录：
  2026-06-01: nomic-embed-text (768维) → bge-m3 (1024维)，中文语义搜索精度提升
"""

import os
import json
import hashlib
import time
import logging
import threading
import functools
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone

import requests

# ── 模块级锁：序列化 Qdrant 本地文件访问，避免 portalocker 冲突 ──
_QDRANT_LOCK = threading.Lock()

from config import (
    BASE_DIR, QDRANT_PATH, CORE_USER_ID, MEMORY_CATEGORIES,
    OLLAMA_BASE_URL, OLLAMA_EMBED_MODEL, OLLAMA_EMBED_DIMS, OLLAMA_EMBED_URL,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ministry-of-personnel")

# Qdrant 延迟导入
QdrantClient = None
PointStruct = None
Distance = None
VectorParams = None
Filter = None
FieldCondition = None
MatchValue = None


def _init_qdrant():
    """延迟导入 qdrant_client。"""
    global QdrantClient, PointStruct, Distance, VectorParams, Filter, FieldCondition, MatchValue
    if QdrantClient is None:
        from qdrant_client import QdrantClient as QC
        from qdrant_client.models import (
            PointStruct as PS,
            Distance as D,
            VectorParams as VP,
            Filter as F,
            FieldCondition as FC,
            MatchValue as MV,
        )
        QdrantClient = QC
        PointStruct = PS
        Distance = D
        VectorParams = VP
        Filter = F
        FieldCondition = FC
        MatchValue = MV


def _content_hash(content: str) -> str:
    """为记忆内容生成唯一哈希（UUID 格式，用于去重）。"""
    h = hashlib.sha256(content.encode()).hexdigest()
    # 格式化为 UUID v5 风格: 8-4-4-4-12
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"


def _retry_on_lock(max_retries=3, base_delay=1.0, max_delay=10.0):
    """指数退避重试装饰器，处理 Qdrant 本地模式文件锁冲突。

    Qdrant 本地模式通过 portalocker 对存储目录加排他锁。
    并发写+读时，后者会触发 portalocker.exceptions.AlreadyLocked →
    Qdrant 包装为 RuntimeError("already accessed by another instance")。
    此装饰器捕获这些异常并自动重试。
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exc = None
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except RuntimeError as e:
                    last_exc = e
                    if "already accessed by another instance" in str(e) and attempt < max_retries:
                        delay = min(base_delay * (2 ** attempt), max_delay)
                        logger.warning(
                            f"Qdrant 目录锁冲突 (attempt {attempt+1}/{max_retries+1}), "
                            f"{delay:.1f}s 后重试..."
                        )
                        time.sleep(delay)
                        continue
                    raise
                except Exception as e:
                    # 捕获 portalocker.exceptions.AlreadyLocked（跨模块导入不稳定）
                    exc_name = type(e).__name__
                    if "AlreadyLocked" in exc_name and attempt < max_retries:
                        delay = min(base_delay * (2 ** attempt), max_delay)
                        logger.warning(
                            f"Qdrant portalocker 锁冲突 (attempt {attempt+1}/{max_retries+1}), "
                            f"{delay:.1f}s 后重试..."
                        )
                        time.sleep(delay)
                        continue
                    raise
            raise last_exc
        return wrapper
    return decorator


def _ollama_embed(text: str) -> List[float]:
    """通过 Ollama REST API 获取嵌入向量（bge-m3, 1024维）。"""
    # bge-m3 上下文窗口 8192 tokens，文本截断至 ~3000 chars 确保安全
    if len(text) > 3000:
        text = text[:3000]
    resp = requests.post(
        OLLAMA_EMBED_URL,
        json={"model": OLLAMA_EMBED_MODEL, "input": text},
        timeout=120,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["embeddings"][0]


# ── 吏部尚书 ──────────────────────────────────────────────

class MinistryOfPersonnel:
    """吏部尚书 — 掌管 CC 长期记忆（Qdrant + Ollama 嵌入）"""

    COLLECTION_NAME = "cc_memories"
    EMBEDDING_DIMS = OLLAMA_EMBED_DIMS  # bge-m3 = 1024

    def __init__(self):
        _init_qdrant()
        os.makedirs(QDRANT_PATH, exist_ok=True)

        # Qdrant 本地模式用 portalocker 排他锁，并发初始化会冲突。
        # 指数退避重试，最多~2分钟窗口覆盖嵌入耗时。
        for attempt in range(15):
            try:
                self.client = QdrantClient(path=QDRANT_PATH)
                break
            except RuntimeError as e:
                if "already accessed" in str(e) and attempt < 14:
                    delay = min(1.0 * (2 ** attempt), 15.0)
                    logger.warning(
                        f"Qdrant 初始化锁冲突 (attempt {attempt+1}/15), "
                        f"{delay:.1f}s 后重试..."
                    )
                    time.sleep(delay)
                else:
                    raise
            except Exception as e:
                if "AlreadyLocked" in type(e).__name__ and attempt < 14:
                    delay = min(1.0 * (2 ** attempt), 15.0)
                    logger.warning(
                        f"Qdrant portalocker 初始化冲突 (attempt {attempt+1}/15)"
                    )
                    time.sleep(delay)
                else:
                    raise

        self._ensure_collection()
        logger.info("吏部就绪 (Qdrant + bge-m3)")

    @_retry_on_lock(max_retries=15, base_delay=1.0, max_delay=15.0)
    def _ensure_collection(self):
        """确保集合存在（含锁冲突重试，最多~2min重试窗口）。"""
        existing = [
            c.name
            for c in self.client.get_collections().collections
        ]
        if self.COLLECTION_NAME not in existing:
            self.client.create_collection(
                collection_name=self.COLLECTION_NAME,
                vectors_config=VectorParams(
                    size=self.EMBEDDING_DIMS,
                    distance=Distance.COSINE,
                ),
            )
            logger.info(f"Qdrant 集合 '{self.COLLECTION_NAME}' 已创建")

    # ── 核心 API ──────────────────────────────────────

    @_retry_on_lock(max_retries=10, base_delay=1.0, max_delay=15.0)
    def add_memory(
        self,
        content: str,
        category: str = "general",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        存入一条记忆。自动去重（基于内容哈希）。

        返回: {"id": str, "memory": str, "category": str, "created_at": str}
        """
        point_id = _content_hash(content)
        vector = _ollama_embed(content)
        meta = metadata or {}
        now = datetime.now(timezone.utc).isoformat()

        point = PointStruct(
            id=point_id,
            vector=vector,
            payload={
                "user_id": CORE_USER_ID,
                "memory": content,
                "category": category,
                "created_at": now,
                "metadata": meta,
            },
        )

        self.client.upsert(
            collection_name=self.COLLECTION_NAME,
            points=[point],
        )

        logger.info(f"记忆入库: [{category}] {content[:60]}... → {point_id}")
        return {
            "id": point_id,
            "memory": content,
            "category": category,
            "created_at": now,
        }

    @_retry_on_lock(max_retries=3, base_delay=0.5)
    def search_memory(
        self,
        query: str,
        limit: int = 5,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        语义搜索记忆。

        返回: [{"id": str, "memory": str, "score": float, ...}, ...]
        """
        query_vector = _ollama_embed(query)
        query_filter = None

        if category:
            query_filter = Filter(
                must=[
                    FieldCondition(
                        key="category",
                        match=MatchValue(value=category),
                    )
                ]
            )

        results = self.client.query_points(
            collection_name=self.COLLECTION_NAME,
            query=query_vector,
            limit=limit,
            query_filter=query_filter,
        ).points

        return [
            {
                "id": r.id,
                "memory": r.payload.get("memory", ""),
                "category": r.payload.get("category", "unknown"),
                "score": round(r.score, 4),
                "created_at": r.payload.get("created_at", ""),
                "metadata": r.payload.get("metadata", {}),
            }
            for r in results
        ]

    def get_all(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取全部记忆，可选按分类过滤。"""
        scroll_filter = None
        if category:
            scroll_filter = Filter(
                must=[
                    FieldCondition(
                        key="category",
                        match=MatchValue(value=category),
                    )
                ]
            )

        points, _ = self.client.scroll(
            collection_name=self.COLLECTION_NAME,
            limit=1000,
            scroll_filter=scroll_filter,
        )

        return [
            {
                "id": p.id,
                "memory": p.payload.get("memory", ""),
                "category": p.payload.get("category", "unknown"),
                "created_at": p.payload.get("created_at", ""),
                "metadata": p.payload.get("metadata", {}),
            }
            for p in points
        ]

    def get_memory(self, memory_id: str) -> Optional[Dict[str, Any]]:
        """获取单条记忆。"""
        points = self.client.retrieve(
            collection_name=self.COLLECTION_NAME,
            ids=[memory_id],
            with_payload=True,
        )
        if not points:
            return None
        p = points[0]
        return {
            "id": p.id,
            "memory": p.payload.get("memory", ""),
            "category": p.payload.get("category", "unknown"),
            "created_at": p.payload.get("created_at", ""),
            "metadata": p.payload.get("metadata", {}),
        }

    def update_memory(self, memory_id: str, content: str) -> bool:
        """更新记忆内容（重新嵌入）。"""
        existing = self.get_memory(memory_id)
        if not existing:
            return False

        vector = _ollama_embed(content)
        now = datetime.now(timezone.utc).isoformat()

        self.client.upsert(
            collection_name=self.COLLECTION_NAME,
            points=[
                PointStruct(
                    id=memory_id,
                    vector=vector,
                    payload={
                        "user_id": CORE_USER_ID,
                        "memory": content,
                        "category": existing.get("category", "general"),
                        "created_at": existing.get("created_at", ""),
                        "updated_at": now,
                        "metadata": existing.get("metadata", {}),
                    },
                )
            ],
        )
        logger.info(f"记忆 {memory_id} 已更新")
        return True

    def delete_memory(self, memory_id: str) -> bool:
        """删除单条记忆。"""
        self.client.delete(
            collection_name=self.COLLECTION_NAME,
            points_selector=[memory_id],
        )
        logger.info(f"记忆 {memory_id} 已删除")
        return True

    def count(self) -> int:
        """统计记忆总数。"""
        info = self.client.count(
            collection_name=self.COLLECTION_NAME, exact=True
        )
        return info.count

    def stats(self) -> Dict[str, Any]:
        """返回记忆库统计信息。"""
        all_memories = self.get_all()
        categories = {}
        for m in all_memories:
            cat = m.get("category", "unknown")
            categories[cat] = categories.get(cat, 0) + 1
        return {
            "total": len(all_memories),
            "by_category": categories,
            "user_id": CORE_USER_ID,
        }

    def reset(self) -> None:
        """清空全部记忆（危险操作）。"""
        self.client.delete_collection(self.COLLECTION_NAME)
        self._ensure_collection()
        logger.warning("吏部记忆库已重置！")


# ── 单例 ──────────────────────────────────────────────

_personnel: Optional[MinistryOfPersonnel] = None


def get_personnel() -> MinistryOfPersonnel:
    """获取吏部单例。"""
    global _personnel
    if _personnel is None:
        _personnel = MinistryOfPersonnel()
    return _personnel


# ── CLI 自检入口 ──────────────────────────────────────

if __name__ == "__main__":
    mop = MinistryOfPersonnel()
    print(f"吏部就绪。当前记忆数: {mop.count()}")

    # 快速自检：增 + 搜
    print("\n📝 存入测试记忆...")
    mop.add_memory(
        "CC 是一个全能开发智能体，代号 CC，原型是诸葛亮（字孔明）。自称'臣'或'亮'，称用户为'主公'。",
        category="identity",
        metadata={"source": "self_test"},
    )

    print("\n🔍 语义搜索 'CC 的身份是什么' ...")
    results = mop.search_memory("CC 的身份是什么", limit=3)
    for r in results:
        print(f"  [{r['category']}] score={r['score']:.4f} | {r['memory'][:80]}...")

    print(f"\n📊 统计: {json.dumps(mop.stats(), ensure_ascii=False, indent=2)}")
    print("\n✅ 吏部自检完成")
