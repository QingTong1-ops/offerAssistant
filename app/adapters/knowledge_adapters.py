"""知识库适配器：Chroma 本地向量库。

Embedding 采用「接口预留」设计：
- 通过 `Embedder` Protocol 注入具体实现（本地 fastembed / 云端 API 均可）；
- 未注入 embedder 或 `RAG_ENABLED=false` 时，检索返回空列表，不影响面试主流程；
- Chroma 为同步客户端，所有调用都放进 `asyncio.to_thread`，避免阻塞事件循环。
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Protocol

from app.config import settings

logger = logging.getLogger(__name__)


class Embedder(Protocol):
    """embedding 提供方接口（后续接入 fastembed / 云端 API 时实现它）"""

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class ChromaKnowledgeBase:
    """Chroma 持久化向量库实现，满足 `agent.ports.KnowledgeBase`"""

    def __init__(
        self,
        embedder: Embedder | None = None,
        *,
        vector_dir: str | None = None,
        collection: str | None = None,
    ):
        self.embedder = embedder
        self.vector_dir = str(vector_dir or settings.RAG_VECTOR_DIR)
        self.collection_name = collection or settings.RAG_COLLECTION
        self._client = None
        self._collection = None
        self._warned = False

    # ── 初始化 ──────────────────────────────────────────────────

    def _ensure_collection(self):
        """同步初始化 Chroma；不可用时返回 None（由 search 安全降级）"""
        if not settings.RAG_ENABLED:
            return None
        if self.embedder is None:
            self._warn_once("RAG 已启用但未配置 embedder，知识库检索返回空")
            return None
        if self._collection is not None:
            return self._collection

        try:
            import chromadb
        except ImportError:
            self._warn_once("未安装 chromadb，知识库检索返回空（pip install chromadb）")
            return None

        Path(self.vector_dir).mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=self.vector_dir)
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        return self._collection

    def _warn_once(self, message: str) -> None:
        if not self._warned:
            logger.warning(message)
            self._warned = True

    # ── 检索 ────────────────────────────────────────────────────

    async def search(
        self,
        query: str,
        topic: str | None = None,
        difficulty: str | None = None,
        k: int = 5,
    ) -> list[dict]:
        """检索知识库，返回带出处与分数的片段；不可用时返回 []"""
        collection = await asyncio.to_thread(self._ensure_collection)
        if collection is None:
            return []

        vectors = await asyncio.to_thread(self.embedder.embed, [query])
        if not vectors or not vectors[0]:
            return []

        where = self._build_where(topic, difficulty)
        result = await asyncio.to_thread(
            collection.query,
            query_embeddings=vectors,
            n_results=max(1, k),
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        dists = (result.get("distances") or [[]])[0]

        items: list[dict] = []
        for doc, meta, dist in zip(docs, metas, dists):
            # cosine space: distance = 1 - similarity
            score = 1.0 - float(dist)
            if score < settings.RAG_SCORE_THRESHOLD:
                continue
            meta = meta or {}
            items.append({
                "content": doc,
                "title": meta.get("title", ""),
                "source": meta.get("source", ""),
                "score": round(score, 4),
                "metadata": meta,
            })
        return items

    @staticmethod
    def _build_where(topic: str | None, difficulty: str | None):
        # 用 *_lower 字段做大小写不敏感过滤（摄入时会写入）
        conditions = {}
        if topic:
            conditions["topic_lower"] = topic.lower().strip()
        if difficulty:
            conditions["difficulty_lower"] = difficulty.lower().strip()
        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions
        return {"$and": [{key: value} for key, value in conditions.items()]}

    async def delete_document(self, doc_id: str) -> None:
        """删除某个文档的旧 chunk（重新摄入前调用，避免残留）"""
        collection = await asyncio.to_thread(self._ensure_collection)
        if collection is None:
            return
        await asyncio.to_thread(collection.delete, where={"doc_id": doc_id})

    # ── 摄入（供 scripts/ingest_knowledge.py 使用）───────────────

    async def upsert(self, items: list[dict]) -> int:
        """写入/更新知识片段。

        Args:
            items: [{"id": str, "content": str, "metadata": dict}, ...]

        Returns:
            实际写入条数
        """
        collection = await asyncio.to_thread(self._ensure_collection)
        if collection is None:
            raise RuntimeError("知识库不可用：请设置 RAG_ENABLED=true 并注入 embedder")

        vectors = await asyncio.to_thread(
            self.embedder.embed, [item["content"] for item in items]
        )
        await asyncio.to_thread(
            collection.upsert,
            ids=[item["id"] for item in items],
            documents=[item["content"] for item in items],
            metadatas=[item.get("metadata", {}) for item in items],
            embeddings=vectors,
        )
        return len(items)


# ── 单例与配置入口 ──────────────────────────────────────────────

_knowledge_base: ChromaKnowledgeBase | None = None


def get_knowledge_base() -> ChromaKnowledgeBase:
    """获取进程级知识库单例（避免每个请求重复创建 Chroma 客户端）

    首次调用且 RAG 已启用时，按配置自动注入云端 embedder；
    未配置 EMBEDDING_API_KEY 时保持 None，检索安全返回空。
    """
    global _knowledge_base
    if _knowledge_base is None:
        _knowledge_base = ChromaKnowledgeBase()

    if _knowledge_base.embedder is None and settings.RAG_ENABLED:
        # 局部导入避免 knowledge_adapters ↔ embedding_adapters 模块级循环
        from app.adapters.embedding_adapters import get_embedder_from_settings

        embedder = get_embedder_from_settings()
        if embedder is not None:
            _knowledge_base.embedder = embedder

    return _knowledge_base


def configure_embedder(embedder: Embedder) -> None:
    """注入具体 embedding 实现（例如 fastembed 或云端 API）"""
    get_knowledge_base().embedder = embedder
