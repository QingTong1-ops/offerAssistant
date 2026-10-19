"""知识库离线摄入脚本。

用法：
    python scripts/ingest_knowledge.py --source knowledge --dry-run   # 只切分、看统计
    python scripts/ingest_knowledge.py --source knowledge              # 写入 Chroma

说明：
- 支持 .md / .txt，可选 front matter（--- key: value ---）；
- embedding 从 settings 自动装配（硅基流动 BAAI/bge-m3）；未配置 key 时拒绝写入；
- 切分参数读取 settings.RAG_CHUNK_SIZE / RAG_CHUNK_OVERLAP。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

# 允许从仓库根目录直接运行
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.adapters.knowledge_adapters import get_knowledge_base  # noqa: E402
from app.config import settings  # noqa: E402

# Windows 控制台默认 GBK，统一 UTF-8 避免中文乱码
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

SUPPORTED_SUFFIXES = {".md", ".txt"}


def parse_front_matter(text: str) -> tuple[dict, str]:
    """解析简单的 --- key: value --- 头，返回 (metadata, body)"""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    meta: dict[str, str] = {}
    for line in text[3:end].splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            value = value.strip()
            # 兼容 JSON 风格的双引号（抓取脚本写入的就是这种）
            if len(value) >= 2 and value[0] == value[-1] == '"':
                try:
                    value = json.loads(value)
                except json.JSONDecodeError:
                    value = value[1:-1]
            elif len(value) >= 2 and value[0] == value[-1] == "'":
                value = value[1:-1]
            meta[key.strip()] = value
    return meta, text[end + 4:].lstrip("\n")


def first_heading(text: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#"):
            return line.lstrip("#").strip()
    return ""


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """按段落/句号优先切分中文文本（无第三方依赖）"""
    text = text.strip()
    if not text:
        return []

    chunks: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + size, length)
        if end < length:
            window = text[start:end]
            for sep in ("\n\n", "\n", "。", "；", "！", "？", "，", " "):
                idx = window.rfind(sep)
                if idx > int(size * 0.6):
                    end = start + idx + len(sep)
                    break
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= length:
            break
        start = max(end - overlap, start + 1)
    return chunks


def load_documents(source: Path, topics: list[str] | None = None) -> list[dict]:
    """扫描目录，返回 [{id, content, metadata}]"""
    topic_filter = {t.lower() for t in topics} if topics else None
    items: list[dict] = []
    for path in sorted(source.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue

        raw = path.read_text(encoding="utf-8", errors="ignore")
        front, body = parse_front_matter(raw)
        rel = path.relative_to(source).as_posix()
        parts = path.relative_to(source).parts

        topic = front.get("topic") or (parts[0] if len(parts) > 1 else path.stem)
        if topic_filter and topic.lower() not in topic_filter:
            continue

        title = front.get("title") or first_heading(body) or path.stem
        difficulty = front.get("difficulty", "medium")
        question_type = front.get("question_type", "concept")

        for index, chunk in enumerate(
            chunk_text(body, settings.RAG_CHUNK_SIZE, settings.RAG_CHUNK_OVERLAP)
        ):
            items.append({
                "id": f"{rel}::{index}",
                "content": chunk,
                "metadata": {
                    "doc_id": rel,
                    "chunk_id": f"{rel}::{index}",
                    "title": title,
                    "topic": topic,
                    "topic_lower": topic.lower().strip(),
                    "difficulty": difficulty,
                    "difficulty_lower": difficulty.lower().strip(),
                    "question_type": question_type,
                    "source": rel,
                    "lang": front.get("lang", "zh"),
                },
            })
    return items


async def run(source: Path, dry_run: bool, topics: list[str] | None = None) -> int:
    if not source.exists():
        print(f"源目录不存在: {source}")
        return 1

    items = load_documents(source, topics)
    print(f"扫描目录: {source}")
    if topics:
        print(f"topic 过滤: {', '.join(topics)}")
    print(f"片段数量: {len(items)}")
    if not items:
        print("没有可摄入的 .md/.txt 文件")
        return 0

    if dry_run:
        for item in items[:5]:
            print("-" * 60)
            print(f"id      : {item['id']}")
            print(f"topic   : {item['metadata']['topic']}")
            print(f"title   : {item['metadata']['title']}")
            print(f"content : {item['content'][:120]}...")
        return 0

    kb = get_knowledge_base()
    if not settings.RAG_ENABLED:
        print("RAG_ENABLED=false。请先在 .env 中设为 true。")
        return 2
    if kb.embedder is None:
        print(
            "未配置 embedding：请在 .env.secret 中设置\n"
            "  EMBEDDING_API_KEY=...\n"
            "  EMBEDDING_BASE_URL=https://api.siliconflow.cn/v1\n"
            "  EMBEDDING_MODEL=BAAI/bge-m3\n"
            "并确保 RAG_ENABLED=true。"
        )
        return 2

    # 按文档分组：先删除该文档旧 chunk，再写入，避免文档变短后残留
    groups: dict[str, list[dict]] = {}
    for item in items:
        groups.setdefault(item["metadata"]["doc_id"], []).append(item)

    written = 0
    for doc_id, group in groups.items():
        await kb.delete_document(doc_id)
        written += await kb.upsert(group)

    print(
        f"已写入 {written} 个片段（{len(groups)} 篇文档）到 Chroma: "
        f"{settings.RAG_VECTOR_DIR}"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="知识库离线摄入")
    parser.add_argument("--source", default="knowledge", help="知识文档目录")
    parser.add_argument("--topic", action="append", help="只摄入指定 topic（可重复）")
    parser.add_argument("--dry-run", action="store_true", help="只切分预览，不写库")
    args = parser.parse_args()
    return asyncio.run(run(Path(args.source), args.dry_run, args.topic))


if __name__ == "__main__":
    raise SystemExit(main())
