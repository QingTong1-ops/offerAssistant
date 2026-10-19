"""云端 Embedding 适配器：硅基流动（OpenAI 兼容 /v1/embeddings）。

- 默认模型：`BAAI/bge-m3`（1024 维）；
- `embed()` 为同步方法；调用方（ChromaKnowledgeBase）已用 `asyncio.to_thread` 包裹，
  不会阻塞 FastAPI 事件循环；
- 支持批量与简单的 429/5xx 指数退避重试。

配置（.env.secret）：
    EMBEDDING_API_KEY=...
    EMBEDDING_BASE_URL=https://api.siliconflow.cn/v1
    EMBEDDING_MODEL=BAAI/bge-m3
"""

from __future__ import annotations

import logging
import time

import httpx

from app.adapters.knowledge_adapters import Embedder
from app.config import settings

logger = logging.getLogger(__name__)

_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class SiliconFlowEmbedder(Embedder):
    """硅基流动 embedding 实现"""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str | None = None,
        model: str | None = None,
        batch_size: int | None = None,
        timeout_s: float | None = None,
        max_retries: int = 2,
        client: httpx.Client | None = None,
    ):
        if not api_key:
            raise ValueError("EMBEDDING_API_KEY 未配置")

        self._api_key = api_key
        self._base_url = (base_url or settings.EMBEDDING_BASE_URL).rstrip("/")
        self._model = model or settings.EMBEDDING_MODEL
        self._batch_size = max(1, batch_size or settings.EMBEDDING_BATCH_SIZE)
        self._max_retries = max(0, max_retries)

        self._own_client = client is None
        self._client = client or httpx.Client(
            timeout=timeout_s or settings.EMBEDDING_TIMEOUT_S
        )

    # ── 对外接口 ────────────────────────────────────────────────

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start:start + self._batch_size]
            vectors.extend(self._embed_batch(batch))
        return vectors

    def close(self) -> None:
        if self._own_client:
            self._client.close()

    # ── 内部实现 ────────────────────────────────────────────────

    def _embed_batch(self, batch: list[str]) -> list[list[float]]:
        url = f"{self._base_url}/embeddings"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {"model": self._model, "input": batch}

        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.post(url, json=payload, headers=headers)
                if response.status_code in _RETRYABLE_STATUS:
                    raise httpx.HTTPStatusError(
                        f"retryable status {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                data = response.json()
                items = sorted(
                    data.get("data", []), key=lambda item: item.get("index", 0)
                )
                if len(items) != len(batch):
                    raise RuntimeError(
                        f"embedding 返回数量不匹配: {len(items)} != {len(batch)}"
                    )
                return [
                    [float(value) for value in item["embedding"]]
                    for item in items
                ]
            except Exception as e:  # noqa: BLE001 — 统一重试/收敛为 RuntimeError
                last_error = e
                if attempt < self._max_retries:
                    delay = 2 ** attempt
                    logger.warning(
                        "embedding 请求失败（第 %s 次），%.1fs 后重试: %s",
                        attempt + 1,
                        delay,
                        e,
                    )
                    time.sleep(delay)

        raise RuntimeError(f"SiliconFlow embedding 失败: {last_error}")


def get_embedder_from_settings() -> Embedder | None:
    """按配置创建 embedder；未配置 key 时返回 None（RAG 安全降级）"""
    if not settings.EMBEDDING_API_KEY:
        return None
    return SiliconFlowEmbedder(settings.EMBEDDING_API_KEY)
