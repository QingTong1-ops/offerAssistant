"""抓取 xiaolincoding.com 文章，转换为知识库 Markdown。

用法：
    python scripts/scrape_knowledge.py --dry-run --limit 3
    python scripts/scrape_knowledge.py --out knowledge/xiaolincoding
    python scripts/scrape_knowledge.py --out knowledge/xiaolincoding --topic redis --topic mysql

说明：
- 只抓公开页面，遵守 robots.txt（该站为 User-agent: * 且无 Disallow）；
- 默认限速 0.4s/页，带重试；
- 输出带 front matter（title/topic/difficulty/source/source_url），供 ingest_knowledge.py 摄入；
- 仅建议用于个人学习，请勿二次公开发布抓取内容。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup, NavigableString, Tag

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = "https://www.xiaolincoding.com"
SITEMAP_URL = f"{BASE}/sitemap.xml"
USER_AGENT = "Mozilla/5.0 (compatible; OfferAssistant-KB/1.0; personal study)"
SKIP_PATH_HINTS = ("404.html",)


# ── 抓取 ────────────────────────────────────────────────────────

def fetch(client: httpx.Client, url: str, retries: int = 3) -> str | None:
    for attempt in range(retries):
        try:
            response = client.get(url)
            if response.status_code == 200:
                return response.text
            if response.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 ** attempt)
                continue
            print(f"  [skip] {response.status_code} {url}")
            return None
        except httpx.HTTPError as e:
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            print(f"  [error] {type(e).__name__} {url}")
    return None


def load_sitemap(client: httpx.Client) -> list[str]:
    xml = fetch(client, SITEMAP_URL)
    if not xml:
        return []
    urls = re.findall(r"<loc>(.*?)</loc>", xml)
    return [u for u in urls if u.endswith(".html")]


# ── HTML → Markdown ─────────────────────────────────────────────

def _inline_text(node: Tag) -> str:
    # VuePress 会在标题里插入 <a class="header-anchor">#</a>，需剔除
    for anchor in node.select("a.header-anchor"):
        anchor.decompose()
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def node_to_md(node, out: list[str]) -> None:
    if isinstance(node, NavigableString):
        text = str(node)
        if text.strip():
            out.append(text)
        return
    if not isinstance(node, Tag):
        return

    name = node.name.lower()
    if name in ("script", "style", "nav"):
        return

    if name in ("h1", "h2", "h3", "h4"):
        level = int(name[1])
        text = _inline_text(node)
        if text:
            out.append(f"\n\n{'#' * level} {text}\n\n")
        return

    if name == "p":
        text = _inline_text(node)
        if text:
            out.append(f"\n\n{text}\n\n")
        return

    if name == "li":
        text = _inline_text(node)
        if text:
            out.append(f"\n- {text}")
        return

    if name == "pre":
        code_node = node.find("code")
        code = (code_node or node).get_text()
        lang = ""
        for candidate in (node, code_node):
            if candidate is None:
                continue
            for cls in candidate.get("class", []):
                if cls.startswith("language-"):
                    lang = cls[len("language-"):]
                    break
            if lang:
                break
        out.append(f"\n\n```{lang}\n{code.strip()}\n```\n\n")
        return

    if name == "code":
        text = node.get_text().strip()
        if text:
            out.append(f"`{text}`")
        return

    if name == "br":
        out.append("\n")
        return

    if name == "img":
        alt = (node.get("alt") or "").strip()
        if alt:
            out.append(f"[图片：{alt}]")
        return

    if name == "table":
        for row in node.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in row.find_all(["th", "td"])]
            if cells:
                out.append("\n| " + " | ".join(cells) + " |")
        out.append("\n")
        return

    if name == "blockquote":
        text = _inline_text(node)
        if text:
            out.append(f"\n> {text}\n")
        return

    for child in node.children:
        node_to_md(child, out)


def extract_article(html: str) -> tuple[str, str]:
    """返回 (title, markdown_body)"""
    soup = BeautifulSoup(html, "html.parser")

    title = ""
    if soup.title:
        title = soup.title.get_text(strip=True).replace(" | 小林coding", "").strip()

    main = (
        soup.select_one("div.theme-default-content")
        or soup.select_one("div.content__default")
        or soup.select_one("main")
    )
    if main is None:
        return title, ""

    for bad in main.select("script, style, .page-edit, .page-nav"):
        bad.decompose()

    out: list[str] = []
    node_to_md(main, out)
    body = "".join(out)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return title, body


# ── 路径与文件 ──────────────────────────────────────────────────

def topic_and_slug(url: str) -> tuple[str, str]:
    path = urlparse(url).path.strip("/")
    parts = path.split("/")
    filename = parts[-1]
    if filename.endswith(".html"):
        filename = filename[:-5]

    topic = parts[0] if len(parts) > 1 else "general"
    rest = parts[1:-1]
    slug = "__".join(rest + [filename]) or "index"
    slug = re.sub(r"[^\w\u4e00-\u9fff.-]+", "-", slug).strip("-")
    return topic, slug


def write_markdown(out_dir: Path, topic: str, slug: str, title: str, body: str, url: str) -> Path:
    path = out_dir / topic / f"{slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    front = (
        "---\n"
        f"title: {json.dumps(title, ensure_ascii=False)}\n"
        f"topic: {json.dumps(topic, ensure_ascii=False)}\n"
        "difficulty: medium\n"
        "question_type: concept\n"
        "source: xiaolincoding.com\n"
        f"source_url: {json.dumps(url, ensure_ascii=False)}\n"
        "lang: zh\n"
        "---\n\n"
    )
    path.write_text(front + body + "\n", encoding="utf-8")
    return path


# ── 主流程 ──────────────────────────────────────────────────────

def run(args) -> int:
    out_dir = Path(args.out)
    with httpx.Client(
        timeout=args.timeout,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        print("读取 sitemap:", SITEMAP_URL)
        urls = load_sitemap(client)
        print("发现页面:", len(urls))

        if args.topic:
            allowed = set(args.topic)
            urls = [u for u in urls if (topic_and_slug(u)[0] in allowed)]
            print("按 topic 过滤后:", len(urls))

        urls = [u for u in urls if not any(hint in u for hint in SKIP_PATH_HINTS)]
        if args.limit:
            urls = urls[: args.limit]

        written = skipped = failed = 0
        total_chars = 0
        per_topic: dict[str, int] = {}

        for index, url in enumerate(urls, 1):
            topic, slug = topic_and_slug(url)
            target = out_dir / topic / f"{slug}.md"

            if args.skip_existing and target.exists():
                skipped += 1
                continue

            html = fetch(client, url)
            if not html:
                failed += 1
                continue

            title, body = extract_article(html)
            if len(body) < args.min_chars:
                skipped += 1
                print(f"  [short:{len(body)}] {url}")
                continue

            title = title or slug

            if args.dry_run:
                print(f"  [{index}/{len(urls)}] {topic}/{slug} | title={title} | chars={len(body)}")
                if index <= 3:
                    print("    preview:", body[:160].replace("\n", " "))
            else:
                write_markdown(out_dir, topic, slug, title, body, url)
                print(f"  [{index}/{len(urls)}] wrote {topic}/{slug}.md ({len(body)} chars)")

            written += 1
            total_chars += len(body)
            per_topic[topic] = per_topic.get(topic, 0) + 1

            if index < len(urls):
                time.sleep(args.delay)

    print("\n完成：")
    print(f"  写入/预览: {written}")
    print(f"  跳过: {skipped}")
    print(f"  失败: {failed}")
    print(f"  总字符: {total_chars}")
    if per_topic:
        print("  按 topic:", ", ".join(f"{k}={v}" for k, v in sorted(per_topic.items())))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="抓取 xiaolincoding.com 生成知识库文档")
    parser.add_argument("--out", default="knowledge/xiaolincoding", help="输出目录")
    parser.add_argument("--topic", action="append", help="只抓指定 topic（可重复）")
    parser.add_argument("--limit", type=int, default=0, help="最多抓取页数（0=全部）")
    parser.add_argument("--delay", type=float, default=0.4, help="每页间隔秒数")
    parser.add_argument("--timeout", type=float, default=20.0, help="单页请求超时")
    parser.add_argument("--min-chars", type=int, default=300, help="正文少于该长度则跳过")
    parser.add_argument("--dry-run", action="store_true", help="只预览，不写文件")
    parser.add_argument("--skip-existing", action="store_true", default=True, help="跳过已存在文件（默认开启）")
    parser.add_argument("--no-skip-existing", dest="skip_existing", action="store_false", help="覆盖已存在文件")
    args = parser.parse_args()
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
