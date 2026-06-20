# Phase 03 Round 2 — 知识图谱子系统技术设计

---

## 文档信息

| 项目 | 内容 |
|------|------|
| 文档名称 | Phase 03 Round 2 知识图谱子系统设计 |
| 日期 | 2026-06-20 |
| 版本 | V1.0 |
| 关联 Spec | [Phase 03 功能完善与推广](specs/phase-03-功能完善与推广.md) |
| 状态 | 待确认 |

---

## 一、范围定义

本子系统对应 Phase 03 spec 模块 3.4「知识图谱构建」，包含：

| 功能 | 说明 |
|------|------|
| 实体抽取 | LLM（Ollama）从文档文本中抽取实体 + 关系三元组，一次调用完成 |
| 图谱存储 | Neo4j 5 Community 存储实体节点 + 关系边 |
| 图谱检索 | Cypher 查询，融入 RAG 多路召回（三路 RRF 融合） |
| 图谱可视化 | 前端 ECharts 力导向图，可交互（拖拽、缩放、点击查看文档） |
| 实体类型配置 | 每个 KnowledgeBase 可配置实体类型列表 |

---

## 二、基础设施：Neo4j

### 2.1 Docker Compose 新增服务

在 `deploy/docker-compose.yml` 的 `services:` 下新增：

```yaml
  neo4j:
    image: neo4j:5.26-community
    container_name: ot-neo4j
    restart: unless-stopped
    environment:
      NEO4J_AUTH: ${NEO4J_AUTH:-neo4j/changeme123}
      NEO4J_server_memory_heap_initial__size: 256m
      NEO4J_server_memory_heap_max__size: 512m
    ports:
      - "7474:7474"   # HTTP
      - "7687:7687"   # Bolt
    volumes:
      - neo4j_data:/data
      - neo4j_logs:/logs
    networks:
      - office-tool
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:7474"]
      interval: 10s
      timeout: 5s
      retries: 5
```

在 `volumes:` 下新增 `neo4j_data:` 和 `neo4j_logs:`。

### 2.2 Config 扩展

在 `src/backend/app/config.py` 的 `Settings` 中添加：

```python
    # ===== Phase 03 Round 2 — Knowledge Graph =====
    neo4j_uri: str = "bolt://neo4j:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "changeme123"
    graph_enabled: bool = True
    graph_extraction_enabled: bool = True
    retrieval_graph_weight: float = 0.15
    graph_top_k: int = 5
```

### 2.3 新增环境变量

`.env.example` 追加：

```bash
# ===== Phase 03 Round 2 — Knowledge Graph =====
NEO4J_URI=bolt://neo4j:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=changeme123
GRAPH_ENABLED=true
GRAPH_EXTRACTION_ENABLED=true
RETRIEVAL_GRAPH_WEIGHT=0.15
GRAPH_TOP_K=5
```

---

## 三、数据模型

### 3.1 Neo4j 图模型

**节点类型：**

| 标签 | 属性 | 说明 |
|------|------|------|
| `Entity` | `id: UUID`, `name: string`, `type: string`, `source_doc_id: string` | 实体节点 |
| `Document` | `doc_id: string`, `filename: string` | 文档引用节点 |

**关系类型：**

| 类型 | 方向 | 属性 | 说明 |
|------|------|------|------|
| `RELATES_TO` | (Entity)-[→]-(Entity) | `relation: string`, `source_doc_id: string`, `confidence: float` | 实体间关系 |
| `MENTIONED_IN` | (Entity)-[→]-(Document) | `count: int` | 实体在文档中出现 |

**索引：**

```cypher
CREATE INDEX entity_name_idx IF NOT EXISTS FOR (e:Entity) ON (e.name);
CREATE INDEX entity_type_idx IF NOT EXISTS FOR (e:Entity) ON (e.type);
CREATE INDEX entity_doc_idx  IF NOT EXISTS FOR (e:Entity) ON (e.source_doc_id);
```

### 3.2 PostgreSQL 扩展

`knowledge_bases` 表新增一列：

```sql
ALTER TABLE knowledge_bases ADD COLUMN entity_types JSONB DEFAULT '["person","organization","date","amount","document_id"]';
```

**不新建 Alembic 迁移** — 通过 Phase 03 Round 2 迁移文件添加此列。

### 3.3 KnowledgeBase ORM 模型扩展

在 `KnowledgeBase` 模型中添加：

```python
entity_types: Mapped[dict | None] = mapped_column(JSON, nullable=True,
    default=lambda: ["person", "organization", "date", "amount", "document_id"])
```

---

## 四、核心组件

### 4.1 Neo4jClient — `app/core/neo4j.py`

```python
class Neo4jClient:
    """Bolt driver wrapper for Neo4j graph operations."""
    
    def __init__(self, uri=None, user=None, password=None):
        self._driver = GraphDatabase.driver(uri or settings.neo4j_uri,
                                            auth=(user or settings.neo4j_user,
                                                  password or settings.neo4j_password))
    
    async def run(self, cypher: str, params: dict = None) -> list[dict]:
        """Execute a Cypher query and return records as dicts."""
    
    async def ensure_indexes(self):
        """Create entity indexes on startup."""
    
    async def close(self):
        """Close the driver."""
```

**依赖：** `pip install neo4j` (>=5.26, 官方 Python 驱动，支持 async)

### 4.2 EntityExtractor — `app/rag/entity_extractor.py`

```python
class EntityExtractor:
    """LLM-based entity + relation extraction."""
    
    EXTRACT_PROMPT = """你是一个实体和关系抽取助手。从以下文档文本中抽取关键实体和它们之间的关系。

需要抽取的实体类型：{entity_types}

返回纯 JSON（不要用 markdown 代码块包裹），格式如下：
{{
  "entities": [
    {{"name": "实体名称", "type": "实体类型"}}
  ],
  "relations": [
    {{"subject": "主体实体名", "relation": "关系名称", "object": "客体实体名"}}
  ]
}}

规则：
1. 实体名称必须精确（不留空白、不缩写），类型必须是上面列出的类型之一
2. 关系描述用简短动词短语（如 "签订于"、"属于"、"引用"、"修订"、"包含"、"大于"）
3. 只返回有明确依据的实体和关系，不要猜测
4. 避免重复 — 同名的同类型实体只出现一次"""
    
    def __init__(self, ollama_client=None):
        self.client = ollama_client or OllamaClient()
    
    async def extract(self, text: str, entity_types: list[str]) -> dict:
        """Returns {"entities": [...], "relations": [...]} or empty on failure."""
```

**实现要点：**
- 长文本分批：单次最多处理 4000 字符文本，超出则合并全文的前 4000 字符 + 后 1000 字符
- 超时处理：Ollama 调用超时 60s，失败返回空结果
- 回退：`GRAPH_EXTRACTION_ENABLED=false` 或 Ollama 不可用时跳过抽取

### 4.3 GraphWriter — `app/rag/graph_writer.py`

```python
class GraphWriter:
    """Writes extracted entities and relations into Neo4j."""
    
    def __init__(self, neo4j_client=None):
        self.neo4j = neo4j_client or Neo4jClient()
    
    async def save(self, doc_id: str, doc_filename: str,
                   entities: list[dict], relations: list[dict]):
        """Merge entities and relations for a document.
        
        - MERGE Entity nodes (match on name+type, create if not exists)
        - MERGE Document reference node
        - CREATE MENTIONED_IN edges (Entity → Document)
        - CREATE RELATES_TO edges between entities
        
        Uses a single Cypher transaction for atomicity.
        """
```

**关键 Cypher：**

```cypher
// 批量 MERGE 实体
UNWIND $entities AS e
MERGE (n:Entity {name: e.name, type: e.type})
ON CREATE SET n.id = randomUUID(), n.source_doc_id = $doc_id

// 创建实体→文档关联
UNWIND $entities AS e
MATCH (n:Entity {name: e.name, type: e.type})
MERGE (d:Document {doc_id: $doc_id})
ON CREATE SET d.filename = $filename
MERGE (n)-[m:MENTIONED_IN]->(d)

// 创建实体间关系
UNWIND $relations AS r
MATCH (a:Entity {name: r.subject})
MATCH (b:Entity {name: r.object})
MERGE (a)-[rel:RELATES_TO {relation: r.relation}]->(b)
ON CREATE SET rel.source_doc_id = $doc_id, rel.confidence = 1.0
```

### 4.4 GraphRetriever — `app/rag/graph_retriever.py`

```python
class GraphRetriever:
    """Retrieves document chunks via graph traversal."""
    
    def __init__(self, neo4j_client=None):
        self.neo4j = neo4j_client or Neo4jClient()
    
    async def retrieve(self, query: str, entity_types: list[str], top_k: int = 5) -> list[dict]:
        """Search entities matching query keywords → traverse to documents → return chunks.
        
        Strategy:
        1. Find entities whose name fuzzy-matches query keywords
        2. Traverse MENTIONED_IN → Document, aggregate by doc_id
        3. Return sorted by match count desc
        """
```

**关键 Cypher：**

```cypher
// 模糊匹配实体名 → 找到关联文档
MATCH (e:Entity)
WHERE e.name CONTAINS $keyword
  AND ($types IS NULL OR e.type IN $types)
MATCH (e)-[:MENTIONED_IN]->(d:Document)
RETURN d.doc_id AS document_id, d.filename AS document_name,
       collect(DISTINCT {name: e.name, type: e.type})[0..5] AS matched_entities,
       count(DISTINCT e) AS entity_count
ORDER BY entity_count DESC
LIMIT $top_k
```

### 4.5 Retriever 修改 — 三路 RRF 融合

修改现有 `app/rag/retriever.py`：

```python
async def retrieve(self, query, knowledge_base_id=None, top_k=None,
                   entity_types=None, graph_enabled=True):
    query_vector = await self.embedder.embed_query(query)
    
    # 原有两路
    vector_results = await self._vector_search(query_vector, knowledge_base_id)
    bm25_results = await self._bm25_search(query, knowledge_base_id)
    
    # 新增图谱路
    graph_results = []
    if graph_enabled and entity_types:
        graph_results = await self._graph_search(query, entity_types)
    
    return self._rrf_fuse_three(vector_results, bm25_results, graph_results, top_k)


async def _graph_search(self, query, entity_types):
    if self.graph_retriever is None:
        return []
    raw = await self.graph_retriever.retrieve(query, entity_types, self.GRAPH_TOP_K)
    # Transform to chunk-like dicts — graph retrieval returns doc-level results
    # For actual chunk-level retrieval, we look up chunks by doc_ids
    return await self._docs_to_chunks(raw)


def _rrf_fuse_three(self, vector, bm25, graph, top_k):
    scores = {}
    content_map = {}
    
    for rank, r in enumerate(vector):
        cid = r["chunk_id"]
        scores[cid] = self.VECTOR_WEIGHT / (self.RRF_K + rank + 1)
        content_map[cid] = r
    
    for rank, r in enumerate(bm25):
        cid = r["chunk_id"]
        scores[cid] = scores.get(cid, 0) + self.BM25_WEIGHT / (self.RRF_K + rank + 1)
        if cid not in content_map:
            content_map[cid] = r
    
    for rank, r in enumerate(graph):
        cid = r["chunk_id"]
        scores[cid] = scores.get(cid, 0) + self.GRAPH_WEIGHT / (self.RRF_K + rank + 1)
        if cid not in content_map:
            content_map[cid] = r
    
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [{**content_map[cid], "rrf_score": round(score, 4)}
            for cid, score in ranked[:top_k]]
```

**注意：** 图谱路权重默认 0.15，与 vector 0.7 + BM25 0.3 保持总和归一化。用户可通过 `RETRIEVAL_GRAPH_WEIGHT` 调整（但不强制总和=1）。

### 4.6 IngestionService 修改

在 `process_document()` 中，chunking 完成后、embedding 之前，插入图谱抽取步骤：

```python
# 3.5. Graph extraction (entity + relation)
if settings.graph_enabled and settings.graph_extraction_enabled:
    try:
        extractor = EntityExtractor()
        kb_entity_types = await self._get_kb_entity_types(session, kb_ids)
        extraction_result = await extractor.extract(text, kb_entity_types)
        if extraction_result["entities"] or extraction_result["relations"]:
            writer = GraphWriter()
            await writer.save(
                str(document_id), document.filename,
                extraction_result["entities"], extraction_result["relations"]
            )
    except Exception:
        logger.exception("Graph extraction failed for document %s — continuing", document_id)
```

### 4.7 Lifespan 初始化

在 `main.py` 的 `lifespan()` 中添加 Neo4j 索引初始化：

```python
try:
    from app.core.neo4j import Neo4jClient
    neo4j = Neo4jClient()
    await neo4j.ensure_indexes()
    application.state.neo4j = neo4j
    logger.info("Neo4j connected and indexes ensured")
except Exception:
    logger.warning("Neo4j not available — graph features disabled", exc_info=True)
```

---

## 五、API 接口

### 5.1 图谱检索 API

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/v1/graph/search` | 图谱检索（独立搜索） |
| GET | `/api/v1/graph/entities` | 获取文档实体列表 |
| GET | `/api/v1/graph/documents/{id}/entities` | 获取某文档关联的实体 |

**`GET /api/v1/graph/search`**：

```
?q=劳动合同&knowledge_base_id=uuid&top_k=5

→ 200
{
  "results": [
    {
      "document_id": "uuid",
      "document_name": "员工手册.pdf",
      "matched_entities": [
        {"name": "劳动合同", "type": "document_id"},
        {"name": "张三", "type": "person"}
      ],
      "score": 0.85
    }
  ]
}
```

**`GET /api/v1/graph/documents/{id}/entities`**：

```
→ 200
{
  "document_id": "uuid",
  "entities": [
    {"name": "张三", "type": "person"},
    {"name": "财务部", "type": "organization"}
  ],
  "relations": [
    {"subject": "张三", "relation": "属于", "object": "财务部"}
  ]
}
```

### 5.2 GraphRouter

创建 `src/backend/app/api/v1/graph.py`，注册到 `main.py`。

---

## 六、Chat API 集成

在 `chat.py` 的 `completions` 端点中，检索时传入实体类型：

```python
# Get entity types from KB (if KB is specified)
entity_types = None
if body.knowledge_base_id:
    async with async_session_factory() as s:
        kb = await s.get(KnowledgeBase, body.knowledge_base_id)
        if kb and kb.entity_types:
            entity_types = kb.entity_types

# Retrieval now includes graph path
context = await retriever.retrieve(
    body.question,
    knowledge_base_id=body.knowledge_base_id,
    entity_types=entity_types,
    graph_enabled=settings.graph_enabled,
)
```

---

## 七、前端图形可视化

### 7.1 新增组件

| 组件 | 路径 | 职责 |
|------|------|------|
| `GraphViewer.tsx` | `src/frontend/src/components/graph/` | ECharts 力导向图，实体节点+关系边 |
| `DocumentEntities.tsx` | `src/frontend/src/components/graph/` | 文档详情页实体列表 |

### 7.2 GraphViewer 实现要点

- **渲染：** ECharts `graph` 系列，`layout: 'force'`
- **交互：** 节点拖拽、滚轮缩放、点击实体高亮关联文档
- **节点颜色：** 按实体类型区分（person=蓝, organization=绿, date=橙, amount=红, document_id=紫）
- **数据源：** 调用 `GET /api/v1/graph/documents/{id}/entities`

### 7.3 路由

| 路由 | 页面 | 说明 |
|------|------|------|
| `/documents/:id/graph` | DocumentGraphPage | 单文档知识图谱视图 |

### 7.4 新增依赖

```json
{
  "echarts": "^5.5",
  "echarts-for-react": "^3.0"
}
```

---

## 八、文件结构（新增/修改）

```
src/backend/
├── app/
│   ├── core/
│   │   └── neo4j.py              ★ Neo4jClient
│   ├── rag/
│   │   ├── entity_extractor.py   ★ EntityExtractor
│   │   ├── graph_writer.py       ★ GraphWriter
│   │   ├── graph_retriever.py    ★ GraphRetriever
│   │   └── retriever.py          ☆ 修改：三路 RRF + GraphRetriever 注入
│   ├── api/v1/
│   │   ├── graph.py              ★ Graph API 路由
│   │   └── chat.py               ☆ 修改：传入 entity_types
│   ├── services/
│   │   └── ingestion.py          ☆ 修改：步骤 3.5 图谱抽取
│   ├── models/
│   │   └── knowledge_base.py     ☆ 修改：entity_types 列
│   └── config.py                 ☆ 修改：Neo4j + graph 配置
├── alembic/versions/
│   └── 004_phase03_round2.py     ★ 迁移：KB.entity_types 列
├── tests/
│   ├── test_neo4j_client.py      ★
│   ├── test_entity_extractor.py  ★
│   ├── test_graph_writer.py      ★
│   ├── test_graph_retriever.py   ★
│   └── test_graph_api.py         ★

src/frontend/src/
├── components/graph/
│   ├── GraphViewer.tsx           ★
│   └── DocumentEntities.tsx      ★
├── hooks/
│   └── useGraph.ts              ★
├── pages/
│   └── DocumentGraphPage.tsx    ★
└── types/
    └── index.ts                  ☆ 新增 Graph 类型

deploy/
└── docker-compose.yml            ☆ 新增 neo4j 服务
```

---

## 九、废弃与回收

| 机制 | 说明 |
|------|------|
| **文档删除** | 删除文档时，Cypher DELETE 该文档的 MENTIONED_IN 边；孤立 Entity 节点保留（可能被其他文档引用） |
| **重新解析** | 每次 ingestion 先 DELETE 该文档的旧实体关联（MENTIONED_IN + RELATES_TO where source_doc_id），再写入新结果 |
| **知识库删除** | 不删除 Neo4j 数据 — 图谱是全局的，跨 KB 共享 |

---

## 十、测试策略

| 测试层 | 文件 | 测什么 |
|--------|------|--------|
| 单元 | `test_entity_extractor.py` | Mock OllamaClient，验证 prompt 模板 + JSON 解析 + 回退逻辑 |
| 单元 | `test_graph_writer.py` | Mock Neo4jClient，验证 Cypher 生成 + 事务参数 |
| 单元 | `test_graph_retriever.py` | Mock Neo4jClient，验证查询 Cypher 生成 + 结果转换 |
| 单元 | `test_neo4j_client.py` | Mock driver，验证连接 + ensure_indexes Cypher |
| 集成 | `test_graph_api.py` | Mock Neo4jClient，验证 API 请求/响应结构 |
| E2E | — | 仅在 Docker 环境下测试（需真实 Neo4j），不在 CI 中运行 |

所有 mock 测试可在 SQLite 内存环境下运行，不依赖 Neo4j。

---

## 十一、配置默认值与回退

```
graph_enabled=true           ← 关闭时：Retriever 跳过图谱路；IngestionService 跳过抽取
graph_extraction_enabled=true ← 关闭时：图谱检索仍可用（已存数据），但新增文档不抽取
retrieval_graph_weight=0.15  ← 图谱路在 RRF 中的权重
graph_top_k=5                ← 图谱检索返回数
```

**宽松回退原则：** 图谱任何组件不可用时（Neo4j 宕机、Ollama 超时、抽取失败）静默跳过，不影响核心文档上传/检索/问答流程。

---

## 十二、验收标准

| # | 验收项 | 标准 |
|---|--------|------|
| 1 | Neo4j 容器健康运行 | `docker compose exec neo4j cypher-shell "RETURN 1"` 正常 |
| 2 | 实体抽取 | 文档上传后 Neo4j 中有对应实体节点，≥ 5 个/篇（mock LLM） |
| 3 | 图谱检索 | `GET /graph/search?q=关键词` 返回匹配文档 |
| 4 | 三路 RRF | Retriever.retrieve() 返回的 results 中有 `_graph_search` 贡献 |
| 5 | 前端可视化 | ECharts 力导向图渲染实体+关系，可拖拽缩放 |
| 6 | 回退 | Neo4j 不可用时，文档上传/问答正常（无图谱路） |

---

*文档结束。待用户确认后进入 writing-plans → 实现。*
