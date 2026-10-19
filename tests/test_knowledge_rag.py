"""知识库 / 云端 Embedding 单元测试（不触网）"""

import json

import httpx
import pytest

from app.adapters.embedding_adapters import SiliconFlowEmbedder


def _mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_embed_batches_and_preserves_order():
    """按 batch_size 分批请求，并按 index 还原顺序"""
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        count = len(payload["input"])
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": i, "embedding": [float(i), 1.0]}
                    for i in range(count)
                ]
            },
        )

    embedder = SiliconFlowEmbedder(
        "test-key", batch_size=2, max_retries=0, client=_mock_client(handler)
    )
    vectors = embedder.embed(["a", "b", "c"])

    assert vectors == [[0.0, 1.0], [1.0, 1.0], [0.0, 1.0]]


def test_embed_empty_input_returns_empty():
    embedder = SiliconFlowEmbedder("test-key", client=_mock_client(lambda r: None))
    assert embedder.embed([]) == []


def test_embed_raises_on_http_error():
    """HTTP 错误在重试耗尽后收敛为 RuntimeError"""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid key"})

    embedder = SiliconFlowEmbedder(
        "bad-key", max_retries=0, client=_mock_client(handler)
    )
    with pytest.raises(RuntimeError, match="SiliconFlow embedding 失败"):
        embedder.embed(["a"])


def test_embed_requires_api_key():
    with pytest.raises(ValueError):
        SiliconFlowEmbedder("")


def test_build_where_multi_condition():
    """topic + difficulty 同时过滤时使用 Chroma 的 $and"""
    from app.adapters.knowledge_adapters import ChromaKnowledgeBase

    assert ChromaKnowledgeBase._build_where(None, None) is None
    assert ChromaKnowledgeBase._build_where("Redis", None) == {
        "topic_lower": "redis"
    }
    assert ChromaKnowledgeBase._build_where("Redis", "Medium") == {
        "$and": [
            {"topic_lower": "redis"},
            {"difficulty_lower": "medium"},
        ]
    }
