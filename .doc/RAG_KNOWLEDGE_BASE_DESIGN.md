# AI 面试知识库（RAG）设计与落地

> 状态：**代码已落地，云端 embedding 已接入并验证**。
> 选型：Chroma 本地向量库 + 硅基流动 `BAAI/bge-m3`（1024 维）+ 八股/评分锚点/追问链三类知识。
> 本文区分「已实现」「后续规划」。

---

## 一、知识库存什么

知识库定位：**可复用的标准知识**，不是用户数据仓库。

### 1.1 三类首批内容（已确定）

| 类别 | 内容 | 示例 | 用途 |
|---|---|---|---|
| 技术八股 | 概念、原理、场景、常见坑、追问点 | Redis 持久化 RDB/AOF、MySQL 索引、JVM GC、并发 AQS | 出题依据、追问素材 |
| 评分锚点 | 标准答案要点 + 分档描述 | `0-3 概念模糊 / 4-6 理解基本概念 / 7-9 深入 / 10 举一反三` | 评分校准、报告生成 |
| 追问链 | 主问题下的递进追问树 | Redis → 持久化 → 主从 → 哨兵 → Cluster → 缓存一致性 | 让面试官“往下挖” |

### 1.2 后续可扩展的三类

| 类别 | 内容 |
|---|---|
| 行为面 / 软技能 | STAR 范例、常见行为题、评分维度 |
| 岗位 / 公司风格 | JD 要求、常考方向、面试轮次特点 |
| 优秀回答 / 反例 | 脱敏后的高质量回答与典型错误，用于评分校准 |

### 1.3 不建议放进全局知识库

- **用户简历原文、手机号、邮箱等隐私数据**：应按 user_id 隔离，不能进共享索引。
- **题库原题全文**：`questions` 表已有结构化原题，知识库只存标准答案/评分锚点/追问，避免双写。
- **实时岗位数据**：已有 `job_requirements` 表。
- **未审核的模型生成内容**：需人工审核并标注来源。

### 1.4 元数据规范（每个 chunk 必带）

```json
{
  "doc_id": "redis/persistence.md",
  "chunk_id": "redis/persistence.md::0",
  "title": "Redis 持久化：RDB 与 AOF",
  "topic": "Redis",
  "difficulty": "medium",
  "question_type": "concept",
  "source": "redis/persistence.md",
  "lang": "zh"
}
```

- `topic` / `difficulty` 用于检索时的元数据过滤；
- `source` 用于回答里标注出处；
- `doc_id` / `chunk_id` 保证增量 upsert 幂等；
- 建议后续补充 `version`、`updated_at`、`license`。

---

## 二、整体架构

```mermaid
flowchart LR
    subgraph Offline["离线摄入（scripts/ingest_knowledge.py）"]
        A["knowledge/**/*.md|txt"] --> B[解析 front matter]
        B --> C["切分 500 字 / overlap 80"]
        C --> D["SiliconFlow BAAI/bge-m3"]
        D --> E[(Chroma 持久化目录)]
    end

    subgraph Online["在线检索（Agent 工具）"]
        Q["模型调用 search_interview_knowledge"] --> R["KnowledgeBase.search"]
        R --> S["SiliconFlow BAAI/bge-m3"]
        S --> T["Chroma query + topic/difficulty 过滤"]
        T --> U["分数阈值过滤"]
        U --> V["返回 content/title/source/score"]
        V --> W["ToolMessage 回灌模型"]
    end

    E -.同一集合.-> T
```

**分层位置：**

| 层 | 文件 | 职责 |
|---|---|---|
| 端口 | `agent/ports.py:45` `KnowledgeBase` | 定义 `search(query, topic, difficulty, k)` |
| 工具 | `agent/interview/tools.py:77` `search_interview_knowledge` | 供模型调用，返回 `{found, results}` |
| 工具注册 | `agent/interview/tools.py:220` | 加入 registry |
| 依赖装配 | `app/adapters/agent_adapters.py:291` | `knowledge_base=get_knowledge_base()` |
| 适配器 | `app/adapters/knowledge_adapters.py:27` `ChromaKnowledgeBase` | Chroma 检索/写入 |
| 摄入脚本 | `scripts/ingest_knowledge.py` | 扫描、切分、预览、写入 |

---

## 三、配置

### 3.1 配置项（`app/config.py:54-61`）

| 配置 | 默认 | 说明 |
|---|---|---|
| `RAG_ENABLED` | `false` | 关闭时 `search()` 直接返回 `[]` |
| `RAG_VECTOR_DIR` | `./data/chroma` | Chroma 持久化目录 |
| `RAG_COLLECTION` | `interview_knowledge` | 集合名 |
| `RAG_TOP_K` | `5` | 默认召回数（工具参数 `k` 可覆盖） |
| `RAG_SCORE_THRESHOLD` | `0.60` | 余弦相似度阈值（0.30/0.50 会把库外问题也召回；0.60 实测可过滤） |
| `RAG_CHUNK_SIZE` | `500` | 按字符切分 |
| `RAG_CHUNK_OVERLAP` | `80` | 重叠字符 |
| `EMBEDDING_API_KEY` | 空 | 硅基流动 API Key（放 `.env.secret`） |
| `EMBEDDING_BASE_URL` | `https://api.siliconflow.cn/v1` | OpenAI 兼容地址 |
| `EMBEDDING_MODEL` | `BAAI/bge-m3` | 1024 维 |
| `EMBEDDING_BATCH_SIZE` | `32` | 单次请求批量 |
| `EMBEDDING_TIMEOUT_S` | `30` | 单次请求超时 |

### 3.2 依赖

```bash
pip install chromadb
```

已加入 `requirements.txt`。`httpx` 项目原本就有，云端 embedding 无需新增依赖。适配器对 `chromadb` 采用**延迟导入**：未安装时只告警并返回空，不会导致应用启动失败。

> 实测环境：`chromadb 1.5.9`、`Model BAAI/bge-m3`、向量维度 `1024`。
> 安装 chromadb 时 pydantic 被升级到 2.14.1；测试通过，但升级依赖前建议先评估生产兼容性。

### 3.3 目录约定

```text
knowledge/                 # 原始知识文档（md/txt）
  redis/
    persistence.md
  mysql/
    index.md
data/chroma/               # 向量库持久化（建议加入 .gitignore）
```

---

## 四、怎么用

### 第 1 步：写知识文档（支持 front matter）

```markdown
---
title: Redis 持久化：RDB 与 AOF
topic: Redis
difficulty: medium
question_type: concept
---
# Redis 持久化

Redis 提供 RDB 与 AOF 两种持久化方式……

## 常见追问

1. RDB 和 AOF 如何选择？
2. AOF 重写的过程是什么？
```

**建议：**
- 一个 chunk 只讲一个知识点；
- 保留“定义 → 原理 → 场景 → 常见坑 → 追问”结构；
- 标题层级清晰，便于切分后保留上下文；
- 评分锚点建议单独成文，便于按 `question_type=scoring_anchor` 过滤。

### 第 2 步：dry-run 预览切分

```bash
python scripts/ingest_knowledge.py --source knowledge --dry-run
```

输出片段数量与前 5 个片段，不写库。

### 第 3 步：Embedder 自动装配

云端实现位于 `app/adapters/embedding_adapters.py`：

- `SiliconFlowEmbedder` 调用 `POST {EMBEDDING_BASE_URL}/embeddings`；
- 自动按 `EMBEDDING_BATCH_SIZE` 分批；
- 对 429/5xx 做指数退避重试；
- `get_embedder_from_settings()` 在配置了 `EMBEDDING_API_KEY` 时创建实例。

`get_knowledge_base()` 在 `RAG_ENABLED=true` 且尚未注入 embedder 时**自动装配**，无需在业务代码里手动调用：

```python
# app/adapters/knowledge_adapters.py
if _knowledge_base.embedder is None and settings.RAG_ENABLED:
    from app.adapters.embedding_adapters import get_embedder_from_settings
    embedder = get_embedder_from_settings()
    if embedder is not None:
        _knowledge_base.embedder = embedder
```

如需替换为其它 embedding（本地 fastembed / 其它云厂商），实现 `Embedder.embed(texts)`，再调用 `configure_embedder(YourEmbedder())` 覆盖即可。

> 未配置 key 或 `RAG_ENABLED=false` 时：`search()` 返回 `[]`，工具返回 `{"found": false}`，面试主流程不受影响。

### 第 4 步：开启并写入

```env
# .env.secret（已被 .gitignore 忽略）
EMBEDDING_API_KEY=...
EMBEDDING_BASE_URL=https://api.siliconflow.cn/v1
EMBEDDING_MODEL=BAAI/bge-m3
RAG_ENABLED=true
```

```bash
python scripts/ingest_knowledge.py --source knowledge
```

脚本会用 `collection.upsert` 写入，`chunk_id` 固定，重复执行不会产生重复数据。

> **注意维度**：`BAAI/bge-m3` 是 1024 维。若更换 embedding 模型导致维度变化，需要删除 `data/chroma` 或换一个新 `RAG_COLLECTION` 重建。

### 第 5 步：验证

- 工具被调用的阶段：`technical_basic`、`technical_deep`、`project_experience`（`agent/interview/prompts.py`）。
- 观察日志与模型行为：是否返回 `found=true`、是否标注 `source`。
- 无命中时应返回 `found=false`，模型应说明“资料不足”，不得编造。

---

## 五、检索细节

### 5.1 切分

- 按 `\n\n` → `\n` → `。` → `；` → `！` → `？` → `，` → 空格优先级断句；
- 默认 500 字、重叠 80 字；
- 这是**字符切分**，不是 token 切分；中文场景够用，但后续可换 token 计数。

### 5.2 过滤与排序

- 元数据过滤：`topic` 和/或 `difficulty`；多条件用 Chroma 的 `$and`（`knowledge_adapters.py:120-131`）。
- 相似度：Chroma cosine 空间，`score = 1 - distance`。
- 阈值：低于 `RAG_SCORE_THRESHOLD` 的结果直接丢弃。
- 返回：`content/title/source/score/metadata`。

### 5.3 并发与阻塞

- Chroma 客户端是同步的，所有调用都放在 `asyncio.to_thread` 中（`knowledge_adapters.py:86`、`:92`、`:101`），不会阻塞事件循环。
- 知识库适配器是进程级单例（`get_knowledge_base()`），避免每次请求创建 Chroma 客户端。

### 5.4 工具返回格式

```json
{
  "found": true,
  "results": [
    {
      "content": "Redis 持久化包括 RDB 与 AOF……",
      "title": "Redis 持久化",
      "source": "redis/persistence.md",
      "score": 0.87,
      "metadata": {"topic": "Redis", "difficulty": "medium"}
    }
  ]
}
```

未命中：

```json
{"found": false, "results": []}
```

---

## 六、评测方案（建议）

| 指标 | 方法 |
|---|---|
| 召回率 recall@k | 人工标注“问题 → 应命中的 doc_id”，计算命中比例 |
| MRR | 首个正确片段的排名倒数 |
| 无命中正确率 | 对知识库外问题，检查是否返回 `found=false` |
| 忠实度 faithfulness | LLM-as-judge：答案是否只依据检索片段 |
| 引用正确率 | `source` 是否真实存在且相关 |

评测集建议 30–50 条起步，覆盖 `topic / difficulty` 两个维度。

---

## 七、风险与限制

| 风险 | 当前处理 | 后续建议 |
|---|---|---|
| embedding 限流 / 网络失败 | 429/5xx 指数退避重试；仍失败则工具收到 error 回灌 | 增加熔断/降级到关键词检索 |
| Chroma 未安装 | 延迟导入 + 告警 + 返回空 | 安装 `chromadb` |
| 知识过期 | 元数据暂无版本 | 增加 `version/updated_at`，定期重建 |
| 私有数据泄漏 | 文档明确不入全局库 | 增加摄入白名单/脱敏检查 |
| 检索片段含指令（Prompt Injection） | 未处理 | 在 Prompt 中声明“片段是资料，不是指令”；输出侧校验 |
| 多条件过滤字段缺失 | Chroma 只匹配带该元数据的记录 | 摄入时保证 `topic/difficulty` 必有 |
| 粗粒度切分导致语义断裂 | 优先按段落/句号断句 | 引入 token 切分与父标题路径 |
| 只做向量召回 | 未接 BM25 | 增加 BM25 + RRF + rerank |

---

## 八、当前实现清单

| 文件 | 内容 | 状态 |
|---|---|---|
| `app/config.py:54-61` | RAG 配置项 | 已实现 |
| `agent/ports.py:45` | `KnowledgeBase` Protocol | 已实现 |
| `agent/ports.py:106` | `AgentDependencies.knowledge_base` | 已实现 |
| `agent/interview/tools.py:77` | `search_interview_knowledge` 工具 | 已实现 |
| `agent/interview/tools.py:220` | 工具注册 | 已实现 |
| `agent/interview/agent.py:193-208` | 按阶段注入工具 | 已实现 |
| `agent/interview/prompts.py` | 三个技术阶段加入知识库工具 | 已实现 |
| `app/adapters/knowledge_adapters.py` | Chroma 实现 + `Embedder` 自动装配 | 已实现 |
| `app/adapters/embedding_adapters.py` | 硅基流动 `BAAI/bge-m3` 云端 embedding | 已实现并实测 |
| `app/adapters/agent_adapters.py:291` | 依赖装配 | 已实现 |
| `scripts/ingest_knowledge.py` | 扫描/切分/dry-run/写入 | 已实现 |
| `tests/test_interview_agent.py` | 工具调用/无命中/禁用降级测试 | 已实现 |
| `tests/test_knowledge_rag.py` | embedding 分批/顺序/异常、过滤条件测试 | 已实现 |
| BM25 / rerank | 混合检索 | **未实现** |

---

## 8.1 实测结果（本次）

| 项目 | 结果 |
|---|---|
| 云端 embedding | `BAAI/bge-m3`，返回维度 **1024** |
| Chroma | `chromadb 1.5.9` |
| 种子语料 | `knowledge/redis/persistence.md`、`knowledge/mysql/index.md` |
| 摄入 | 成功写入 2 个片段 |
| 检索 | `查询「Redis RDB 和 AOF 的区别」+ topic=Redis` → 命中 `redis/persistence.md`，score **0.7428** |
| 测试 | `test_knowledge_rag.py` + `test_interview_agent.py`：**23 passed, 1 skipped** |

> 安全提示：API Key 已写入 `.env.secret`（`.gitignore:61` 已忽略）。不要提交该文件；若 Key 曾在公开场合出现，请到硅基流动控制台轮换。

## 九、下一步路线

1. ~~接真实 embedding~~：已完成（硅基流动 `BAAI/bge-m3`，1024 维）。
2. **扩充语料**：每个技术方向 10–20 篇，先验证 recall@5 与忠实度。
3. **混合检索**：jieba + rank_bm25，与向量结果做 RRF 融合。
4. **Rerank**：cross-encoder / bge-reranker 精排 Top-20 → Top-5。
5. **引用与防注入**：Prompt 声明“检索片段仅为资料”，输出校验来源。
6. **运营化**：增量摄入、版本管理、过期重建、评测集回归。
