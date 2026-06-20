# OfficeTool — 项目状态快照

> **生成时间:** 2026-06-20  
> **用途:** 终端会话上下文加载，新 Agent 接手时可读取此文件快速了解全局  
> **更新频率:** 每个 Phase 任务完成后更新

---

## 1. 项目概览

**项目名称:** 文档智能解析系统 (OfficeTool)

**总体目标:** 构建企业级文档智能解析平台，支持文档上传/存储/解析、向量检索、RAG 问答。

**开发模式:** Agents + Skills（Subagent-Driven Development），TDD 强制，每个任务 implementer + reviewer 双人制。

**四阶段路线:**

| Phase | 名称 | 状态 |
|-------|------|------|
| Phase 01 | 基础设施搭建 | ✅ 完成 (16/16) |
| Phase 02 | 模型调优与试点 | ✅ 完成 (20/20 + 4 修复) |
| Phase 03 | 功能完善与推广 — Round 1 | ✅ 完成 (14/14) |
| Phase 04 | 未规划 | ❌ 无 spec |

**环境:** Windows 11 Home China 10.0.26200，Docker Desktop 已安装，Ollama Windows 原生部署（CPU 推理）。

---

## 2. 5 项关键技术决策（Phase 02 启动时确认，均为 Option A）

| # | 决策项 | 选定方案 | 版本/参数 |
|---|--------|---------|-----------|
| 1 | LLM 私有化部署 | **Ollama + Qwen2.5** | CPU Q4_K_M 量化，Windows 原生，API 通过 `host.docker.internal:11434` |
| 2 | Embedding 模型 | **BGE-large-zh** (FlagEmbedding) | `BAAI/bge-large-zh-v1.5`，1024 维，CPU fp16 |
| 3 | 分块策略 | **LangChain RecursiveCharacterTextSplitter** | chunk_size=512, chunk_overlap=64, 中文分隔符 |
| 4 | 前端技术栈 | **React + TypeScript + Vite + shadcn/ui** | React 18, Vite 5, TanStack Query |
| 5 | 检索融合 | **RRF (Reciprocal Rank Fusion)** | k=60, vector 权重=0.7, BM25 权重=0.3, Top-5 结果 |

---

## 3. 架构概览

```
┌─────────────────────────────────────────────────────────┐
│                    Nginx (反向代理)                       │
│          /api/v1/* → FastAPI    / → React SPA            │
└─────────────────────────────────────────────────────────┘
                              │
┌─────────────────────────────┼─────────────────────────────┐
│                        FastAPI 后端                         │
│                                                             │
│  ┌──────────┐  ┌───────────┐  ┌──────────┐  ┌──────────┐ │
│  │ /health  │  │/documents │  │/knowledge│  │ /chat    │ │
│  │          │  │ CRUD+S3   │  │ -bases   │  │ SSE     │ │
│  └──────────┘  └───────────┘  └──────────┘  └──────────┘ │
│                                                             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              RAG 管线 (app/rag/)                     │   │
│  │  Chunker → Embedder → Retriever → Generator         │   │
│  │  (512/64)  (BGE)      (RRF k=60)   (Ollama SSE)     │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                             │
│  ┌──────────┐  ┌──────────┐  ┌─────────────┐              │
│  │ OllamaClient│ │MilvusMgr│  │ StorageServ │              │
│  │ (httpx)  │  │(pymilvus)│  │ (MinIO/S3)  │              │
│  └──────────┘  └──────────┘  └─────────────┘              │
└─────────────────────────────────────────────────────────┘
                              │
         ┌────────────────────┼────────────────────┐
         │                    │                     │
    ┌────┴────┐         ┌────┴────┐          ┌────┴────┐
    │PostgreSQL│         │  MinIO  │          │ Milvus  │
    │(元数据)  │         │(文档S3) │          │(向量库) │
    └─────────┘         └─────────┘          └─────────┘
         │                                         │
    ┌────┴────┐                              ┌────┴────┐
    │  etcd   │                              │  Ollama │
    │(Milvus) │                              │(Win宿主机)│
    └─────────┘                              └─────────┘
```

### ORM 模型（6 个表）

| 模型 | 表 | 用途 | Phase |
|------|---|------|-------|
| `Document` | documents | 文档元数据 (MinIO key, status, size) | 01 |
| `KnowledgeBase` | knowledge_bases | 知识库 (name, description) | 02 |
| `KnowledgeBaseDocument` | knowledge_base_documents | M:N 知识库-文档关联 | 02 |
| `Conversation` | conversations | 对话 (可选 FK→knowledge_bases) | 02 |
| `Message` | messages | 消息 (role, content, references_json, feedback) | 02 |
| `Chunk` | chunks | 文档分块 (chunk_index, content, token_count, milvus_id) | 02 |

### API 端点（Phase 01 + 02 合计 15+ 个）

| 方法 | 路径 | 用途 | Phase |
|------|------|------|-------|
| GET | `/api/health` | 健康检查 | 01 |
| POST | `/api/v1/documents/upload` | 上传文档 (MinIO + DB) | 01 |
| GET | `/api/v1/documents` | 文档列表 | 01 |
| GET | `/api/v1/documents/{id}` | 文档详情 | 01 |
| GET | `/api/v1/documents/{id}/status` | 文档处理状态 | 01 |
| POST | `/api/v1/knowledge-bases` | 创建知识库 | 02 |
| GET | `/api/v1/knowledge-bases` | 知识库列表 | 02 |
| GET | `/api/v1/knowledge-bases/{id}` | 知识库详情 | 02 |
| PUT | `/api/v1/knowledge-bases/{id}` | 更新知识库 | 02 |
| DELETE | `/api/v1/knowledge-bases/{id}` | 删除知识库 | 02 |
| POST | `/api/v1/knowledge-bases/{id}/documents` | 添加文档到知识库 | 02 |
| DELETE | `/api/v1/knowledge-bases/{id}/documents/{did}` | 从知识库移除文档 | 02 |
| GET | `/api/v1/knowledge-bases/{id}/documents` | 列出知识库文档 | 02 |
| POST | `/api/v1/chat/completions` | SSE 流式问答 | 02 |
| GET | `/api/v1/chat/history` | 对话历史 (最近 50) | 02 |
| GET | `/api/v1/chat/history/{id}/messages` | 对话消息 | 02 |
| POST | `/api/v1/chat/feedback` | 消息反馈 | 02 |

---

## 4. 关键文件清单

### 后端核心 (`src/backend/`)

| 文件 | 职责 | Phase |
|------|------|-------|
| `app/config.py` | Pydantic Settings，75 行，16 个 Phase 02 新字段 | 01+02 |
| `app/main.py` | FastAPI app 组装、lifespan、CORS、router 注册 | 01+02 |
| `app/core/database.py` | SQLAlchemy async engine + `get_async_session` | 01 |
| `app/core/storage.py` | MinIO 客户端 (S3 API) + `get_storage` | 01 |
| `app/core/ragflow.py` | RAGFlow HTTP 客户端 | 01 |
| `app/core/ollama.py` | Ollama HTTP 客户端 (chat + chat_stream SSE) | 02 |
| `app/core/milvus.py` | MilvusManager (集合创建/HNSW索引/插入/搜索) | 02 |
| `app/rag/chunker.py` | LangChain RecursiveCharacterTextSplitter 分块器 | 02 |
| `app/rag/embedder.py` | BGE-large-zh FlagEmbedding (encode + encode_queries) | 02 |
| `app/rag/retriever.py` | 双路 RRF 融合检索 (vector + BM25 stubs) | 02 |
| `app/rag/generator.py` | RAG prompt 模板 + Ollama SSE 流式生成 | 02 |
| `app/models/` | 6 个 ORM 模型 (Document + 5 个 Phase 02 模型) | 01+02 |
| `app/schemas/` | Pydantic v2 模型 (from_attributes=True) | 01+02 |
| `app/api/v1/documents.py` | 文档 API (upload/list/get/status) | 01 |
| `app/api/v1/knowledge_bases.py` | 知识库 CRUD + 文档关联 API | 02 |
| `app/api/v1/chat.py` | SSE 流式问答 + 历史 + 反馈 API | 02 |

### 迁移 (`src/backend/alembic/versions/`)

| 文件 | 表 | Phase |
|------|---|-------|
| `60cecd3ef206_init_documents_table.py` | documents | 01 |
| `828dc328d61a_add_knowledge_base_and_conversation_.py` | knowledge_bases, conversations, messages, knowledge_base_documents, chunks | 02 |

### 部署 (`deploy/`)

| 文件 | 职责 |
|------|------|
| `docker-compose.yml` | 8 服务编排 (5 核心 + 3 RAGFlow profile-gated) |
| `nginx/nginx.conf` | Nginx 主配置 |
| `nginx/default.conf` | 站点配置 (反向代理) |

### 测试 (`src/backend/tests/`)

| 文件 | 测什么 |
|------|--------|
| `conftest.py` | async_client + async_session fixtures (SQLite 内存数据库) |
| `test_health.py` | 健康检查 |
| `test_storage.py` | MinIO 存储 (mock) |
| `test_documents.py` | 文档 API |
| `test_models.py` | Phase 02 ORM 模型 (4 个新表) |
| `test_schemas_phase02.py` | Phase 02 Pydantic schemas |
| `test_ollama.py` | OllamaClient (mock) |
| `test_chunker.py` | Chunker 分块 |
| `test_embedder.py` | Embedder (mock FlagModel) |
| `test_retriever.py` | Retriever RRF 融合 |
| `test_generator.py` | Generator prompt + streaming |
| `test_milvus.py` | MilvusManager (mock pymilvus) |
| `test_knowledge_bases_api.py` | 知识库 API |
| `test_chat_api.py` | Chat SSE API |

---

## 5. Phase 03 Round 1 — 新增功能

### 新增数据库表 (5 个)

| 模型 | 表 | 用途 |
|------|---|------|
| `Tag` | tags | 全局标签池 (name, color) |
| `DocumentTag` | document_tags | M:N 文档-标签关联 |
| `DocumentVersion` | document_versions | 文档版本快照 (content, parse_result, max 10) |
| `Batch` | batches | 批量操作 (type, status, total/completed/failed) |
| `BatchItem` | batch_items | 批量操作条目 (document_id, status, result_json) |

### 新增 API 端点 (17 个)

| 方法 | 路径 | 用途 | 文件 |
|------|------|------|------|
| GET | `/api/v1/tags` | 标签列表 (支持 ?search=) | tags.py |
| POST | `/api/v1/tags` | 创建标签 (409 重名) | tags.py |
| PUT | `/api/v1/tags/{id}` | 更新标签 | tags.py |
| DELETE | `/api/v1/tags/{id}` | 删除标签 | tags.py |
| GET | `/api/v1/documents/{id}/tags` | 获取文档标签 | tags.py |
| PUT | `/api/v1/documents/{id}/tags` | 设置文档标签 (替换) | tags.py |
| GET | `/api/v1/documents/{id}/versions` | 版本历史列表 | versions.py |
| GET | `/api/v1/documents/{id}/versions/{vid}` | 版本详情 | versions.py |
| POST | `/api/v1/documents/{id}/versions/{vid}/restore` | 恢复版本 | versions.py |
| GET | `/api/v1/dashboard/stats` | 仪表盘统计 (文档/KB/问答/解析) | dashboard.py |
| POST | `/api/v1/batch/import` | 创建批量导入 | batch.py |
| GET | `/api/v1/batch/{id}/status` | 批量状态 | batch.py |
| GET | `/api/v1/batch/{id}/results` | 批量结果 | batch.py |
| DELETE | `/api/v1/batch/{id}` | 取消批量 | batch.py |
| GET | `/api/v1/chat/feedback/report` | 反馈报告 + CSV 导出 | feedback.py |
| GET | `/api/v1/chat/history/search` | 对话历史搜索 | feedback.py |
| POST | `/api/v1/chat/rewrite` | 查询重写 (LLM) | chat.py |

### Chat 增强

- **双路检索**: 原始查询 + LLM 重写查询 → 并行检索 → RRF 融合 (k=60) → 去重 (chunk_id)
- **SSE 事件**: 新增 `event: rewritten` 在 `event: chunk` 之前 (向后兼容)
- **回退机制**: LLM 不可用时自动回退到单路检索

### 前端新增

- **Dashboard 页面**: 4 张统计卡片 + TopQuestions + FeedbackChart (recharts)
- **Batch Upload 页面**: 拖拽上传 + 进度条 + 结果展示
- **7 个新组件**: TagManager, TagSelector, VersionHistory, DashboardCard, TopQuestions, FeedbackChart, BatchProgress
- **6 个新 Hooks**: useTags, useVersions, useDashboard, useBatch, useFeedback, useChatRewrite

### 测试覆盖

40 个测试通过，3 个跳过 (FlagEmbedding 环境)，0 个失败

---

## 6. Phase 02 任务进度 (20/20 全部完成)

```
✅ Task  1: pyproject.toml — 添加 5 个 RAG 依赖
✅ Task  2: Config 扩展 — 16 个新 settings
✅ Task  3: Alembic 迁移 — 5 个新表
✅ Task  4: ORM 模型 — KnowledgeBase + Conversation + Message + Chunk
✅ Task  5: Pydantic Schema — Phase 02 schemas
✅ Task  6: OllamaClient — chat() + chat_stream()
✅ Task  7: Chunker — LangChain RecursiveCharacterTextSplitter
✅ Task  8: Embedder — BGE-large-zh FlagEmbedding
✅ Task  9: Retriever — RRF k=60, dual-path retrieval
✅ Task 10: Generator — RAG prompt + Ollama SSE streaming
✅ Task 11: MilvusManager — collection init + search + insert
✅ Task 12: Knowledge Bases API — 8 端点
✅ Task 13: Chat API — SSE completions + history + feedback
✅ Task 14: Main.py — Lifespan DI + router registration
✅ Task 15: Nginx — SSE 代理 + 前端静态文件
✅ Task 16: Docker Compose — Ollama 环境变量
✅ Task 17: 前端脚手架 — React + Vite + TypeScript + shadcn/ui
✅ Task 18: 前端页面 — 4 页面
✅ Task 19: 后端集成测试
✅ Task 20: 文档更新 + Smoke Test

### Phase 02 Post-Review Fixes (4 groups)
✅ Fix A: API gaps (GET list, DELETE document, document_count)
✅ Fix B: Retriever stubs (vector_search + BM25 + pg_session_factory)
✅ Fix C: Ingestion pipeline (IngestionService + background trigger)
✅ Fix D: RAG lifespan DI + deployment (nginx + frontend Dockerfile)
```

### Git 提交记录 (Phase 02)

```
2d7f53a feat(phase02): add chat API with SSE streaming, history, and feedback
80316ac feat(phase02): add knowledge base CRUD API with tests
b7809fc feat(phase02): add MilvusManager for collection init and vector operations
783cee5 feat(phase02): add Generator with RAG prompt template and Ollama streaming
cdd8331 feat(phase02): add Retriever with dual-path RRF fusion
4f5d004 feat(phase02): add BGE-large-zh Embedder via FlagEmbedding
0744d36 feat(phase02): add Chunker with LangChain RecursiveCharacterTextSplitter
368b65a feat(phase02): add OllamaClient for chat and streaming chat
deeb0ca feat(phase02): add knowledge base and chat Pydantic schemas with tests
5f00b34 feat(phase02): add KnowledgeBase, Conversation, Message, Chunk ORM models with tests
fe472fd feat(phase02): add migration for knowledge_bases, conversations, messages, chunks
de46d92 feat(phase02): add Ollama, embedding, chunking, and retrieval settings
a28f60f feat(phase02): add RAG pipeline dependencies to pyproject.toml
```

**Phase 02 总计:** 32 文件修改，1431 行新增

---

## 8. 项目约定与规范

### 代码规范

- **SQLAlchemy 2.0 async**: 所有模型使用 `sqlalchemy.Uuid` (generic) 兼容 SQLite 测试
- **Pydantic v2**: 所有 schema 使用 `model_config = {"from_attributes": True}` ORM 模式
- **Settings**: pydantic_settings BaseSettings, `extra=ignore`, `.env` 加载
- **TDD**: 每个模块先写 failing test → 实现 → 通过 → commit
- **SSE 格式**: `event: chunk\ndata: {"text":"..."}\n\n` + `event: done\ndata: {...}\n\n`
- **错误格式**: `{"error": "CODE", "message": "中文消息"}`

### SDD 流程

```text
task-brief → implementer(haiku) → review-package → reviewer(haiku) → ledger
```

### 文件路径约定

| 类别 | 路径 |
|------|------|
| Spec | `docs/superpowers/specs/YYYY-MM-DD-<name>-design.md` |
| Plan | `docs/superpowers/plans/YYYY-MM-DD-<name>-implementation.md` |
| Task Brief (临时) | `.superpowers/sdd/task-N-brief.md` |
| Task Report | `docs/superpowers/plans/YYYY-MM-DD-phase02-task-NN-report.md` |
| Review Diff (临时) | `.superpowers/sdd/review-<BASE7>..<HEAD7>.diff` |
| Progress Ledger | `.superpowers/sdd/progress.md` |

---

## 9. 已知问题 / 待解决

| 问题 | 严重度 | 状态 |
|------|--------|------|
| 版本测试 3 个 skip — ingestion 后台任务与测试 session 异步并发冲突 | 🟡 需重构 | 非模型问题，需独立 DB session 管理 |
| pymilvus 3.0.0 安装 (spec 要求 >=2.4.0) — ORM API 仍兼容 | 🟢 无害 | 后续观察 |

### 2026-06-20 Docker 部署修复记录

| # | 问题 | 修复 |
|---|------|------|
| 1 | 迁移索引重复 — `index=True` + `create_index` | 移除冗余 create_index |
| 2 | revision ID 超 varchar(32) | 改为 12 字符文件名校验和 |
| 3 | 前端 dist 未挂载 — 容器重建后丢失 | 挂载 `../src/frontend/dist:/usr/share/nginx/html:ro` |
| 4 | FlagEmbedding 模型 — 容器内无法访问 HF | 宿主机预下载 1.3GB 模型，挂载 `.models:/models` |

---

## 10. 下一步操作

1. **Phase 03 Round 2:** 需要新基础设施 (Redis → 任务队列, Neo4j → 知识图谱)
2. **可选优化:** kb_id 过滤器实现、批量状态细化、版本 diff 视图、ingestion 异步测试隔离
