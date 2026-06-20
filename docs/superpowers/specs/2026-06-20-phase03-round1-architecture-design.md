# Phase 03 Round 1 技术架构设计

---

## 文档信息

| 项目 | 内容 |
|------|------|
| 文档名称 | Phase 03 Round 1 技术架构设计 |
| 日期 | 2026-06-20 |
| 版本 | V1.0 |
| 关联 Spec | [Phase 03 功能完善与推广](../../../specs/phase-03-功能完善与推广.md) |
| 前置架构 | [Phase 02 技术架构设计](2026-06-20-phase02-architecture-design.md) |
| 状态 | 待确认 |

---

## 一、Round 1 范围定义

Phase 03 五个模块中，Round 1 实现**不需要新基础设施**的部分：

| 模块 | Round 1 内容 | 延后到 Round 2 |
|------|-------------|---------------|
| 知识库管理增强 | ✅ 标签系统、版本管理、仪表盘、批量操作 | — |
| 智能问答增强 | ✅ 查询重写、反馈统计、Markdown 表格渲染 | 知识图谱检索 |
| 第三方集成 | — | 全部（需 Redis） |
| 知识图谱 | — | 全部（需 Neo4j） |
| 扩大试点 | — | 全部（代码完成之后） |

---

## 二、新增数据库设计

### 2.1 标签系统

```sql
-- 标签表（全局标签池）
CREATE TABLE tags (
    id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name      VARCHAR(50) NOT NULL UNIQUE,
    color     VARCHAR(7) DEFAULT '#6B7280',  -- hex color
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 文档-标签关联表（多对多）
CREATE TABLE document_tags (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    tag_id      UUID NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    added_at    TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(document_id, tag_id)
);

CREATE INDEX idx_dt_doc_id ON document_tags(document_id);
CREATE INDEX idx_dt_tag_id ON document_tags(tag_id);
```

### 2.2 版本管理

```sql
CREATE TABLE document_versions (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    version_num INTEGER NOT NULL,
    content     TEXT NOT NULL,                -- 全量快照
    parse_result JSONB,                       -- {markdown_url, json_url}
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(document_id, version_num)
);

CREATE INDEX idx_dv_doc_id ON document_versions(document_id);
```

版本号单调递增（1, 2, 3...），每次重解析自动创建新版本。保留最近 10 个版本，超出自动清理最旧版本。

### 2.3 批量操作

```sql
CREATE TABLE batches (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    type        VARCHAR(20) NOT NULL CHECK (type IN ('import', 'delete', 'reparse', 'export')),
    status      VARCHAR(20) NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'running', 'completed', 'failed', 'cancelled')),
    total       INTEGER NOT NULL DEFAULT 0,
    completed   INTEGER NOT NULL DEFAULT 0,
    failed      INTEGER NOT NULL DEFAULT 0,
    error_msg   TEXT,
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    updated_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE batch_items (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    batch_id    UUID NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    document_id UUID REFERENCES documents(id) ON DELETE SET NULL,
    filename    VARCHAR(500),
    status      VARCHAR(20) NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'processing', 'completed', 'failed')),
    error_msg   TEXT,
    result_json JSONB,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_bi_batch_id ON batch_items(batch_id);
```

### 2.4 ER 关系（Round 1 新增）

```
documents ──┬── document_tags ──┬── tags
            ├── document_versions
            ├── chunks
            └── batch_items ── batches
```

---

## 三、新增 API 接口设计

### 3.1 标签 API

| 方法 | 路径 | 说明 | 状态码 |
|------|------|------|--------|
| GET | `/api/v1/tags` | 标签列表（支持 ?search=关键词） | 200 |
| POST | `/api/v1/tags` | 创建标签 | 201 |
| PUT | `/api/v1/tags/{id}` | 编辑标签名称/颜色 | 200 |
| DELETE | `/api/v1/tags/{id}` | 删除标签（级联移除关联） | 204 |
| PUT | `/api/v1/documents/{id}/tags` | 设置文档标签（全量替换） | 200 |
| GET | `/api/v1/documents/{id}/tags` | 获取文档当前标签 | 200 |

**Request/Response**：

```json
// POST /api/v1/tags
{ "name": "财务", "color": "#10B981" }

// → 201
{ "id": "uuid", "name": "财务", "color": "#10B981", "created_at": "..." }

// PUT /api/v1/documents/{id}/tags
{ "tag_ids": ["uuid1", "uuid2"] }

// → 200
{ "document_id": "uuid", "tags": [{"id": "uuid1", "name": "财务", "color": "#10B981"}, ...] }
```

### 3.2 版本 API

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/v1/documents/{id}/versions` | 版本历史列表 |
| GET | `/api/v1/documents/{id}/versions/{vid}` | 获取指定版本内容 |
| POST | `/api/v1/documents/{id}/versions/{vid}/restore` | 恢复到指定版本（创建新版本 = 该版本内容的副本） |

**Request/Response**：

```json
// GET /api/v1/documents/{id}/versions
{ "versions": [
  { "id": "uuid", "version_num": 3, "created_at": "...", "content_preview": "前200字..." },
  { "id": "uuid", "version_num": 2, "created_at": "..." },
  { "id": "uuid", "version_num": 1, "created_at": "..." }
], "current_version": 3 }
```

### 3.3 仪表盘 API

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/v1/dashboard/stats` | 统计数据（支持 ?kb_id 筛选） |

**Response**：

```json
{
  "documents": {
    "total": 156, "pending": 5, "processing": 3, "completed": 145, "failed": 3,
    "success_rate": 0.98
  },
  "knowledge_bases": {
    "total": 8, "total_documents": 120
  },
  "questions": {
    "total": 1430, "today": 42, "avg_per_day": 68,
    "top_questions": [
      {"question": "年假如何计算？", "count": 23},
      {"question": "报销流程是什么？", "count": 18}
    ],
    "feedback_useful": 320, "feedback_not_useful": 45
  },
  "parsing": {
    "avg_time_ms": 3200, "queue_length": 3
  }
}
```

`top_questions` 实现：`SELECT content, COUNT(*) c FROM messages WHERE role='user'
GROUP BY content ORDER BY c DESC LIMIT 10` — 简单的相同文本聚合，不做语义去重（去重由 LLM 查询改写自动处理）。

### 3.4 批量操作 API

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/batch/import` | 批量导入（multipart，多文件） |
| GET | `/api/v1/batch/{id}/status` | 查询批量任务状态 |
| DELETE | `/api/v1/batch/{id}` | 取消批量任务 |
| GET | `/api/v1/batch/{id}/results` | 批量任务结果明细 |

**POST /batch/import**：
```
Content-Type: multipart/form-data
files: [file1, file2, ..., file50]
knowledge_base_id: "uuid" (optional)

→ 202
{ "batch_id": "uuid", "total": 50, "status": "pending" }
```

**GET /batch/{id}/status**：
```json
{ "batch_id": "uuid", "type": "import", "status": "running",
  "total": 50, "completed": 32, "failed": 1, "error_msg": null }
```

### 3.5 查询改写 API

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/chat/rewrite` | 查询改写 |

```json
// Request
{ "question": "年假怎么算？", "knowledge_base_id": "uuid|null" }

// Response
{ "original": "年假怎么算？", "rewritten": "员工年假如何计算", "alternatives": ["员工年假计算方式", "年假天数计算规则"] }
```

改写结果直接用于 Retriever 的第二次检索（原文 + 改写后文本并行召回，RRF 融合）。

### 3.6 反馈统计 API

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/v1/chat/feedback/report` | 反馈统计报告 |
| GET | `/api/v1/chat/feedback/report/csv` | 反馈数据 CSV 导出 |

```json
// GET /chat/feedback/report
{
  "total_feedback": 365,
  "useful": 320, "not_useful": 45,
  "useful_rate": 0.877,
  "by_knowledge_base": [
    {"kb_id": "uuid", "kb_name": "HR制度库", "useful": 120, "not_useful": 10, "rate": 0.923}
  ],
  "recent_not_useful": [
    {"message_id": "uuid", "question": "...", "answer_preview": "...", "created_at": "..."}
  ]
}
```

### 3.7 Chat API 增强

**chat/completions 流式输出增强**：在 `references` 事件中增加 Markdown 表格原始数据（若有），供前端渲染 HTML Table。

**对话历史搜索**：

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/v1/chat/history/search` | 搜索对话历史（?q=关键词 &limit=20） |

---

## 四、RAG 管线增强

### 4.1 查询改写流程

```
用户提问 → QueryRewriter.rewrite(question)
    ├── 原文 → Retriever.retrieve(original)
    └── 改写后 → Retriever.retrieve(rewritten)
              → 两者结果合并，按 chunk_id 去重 → RRF 融合 → Generator.generate()
```

### 4.2 QueryRewriter 实现

```python
class QueryRewriter:
    """LLM-based query rewriting for improved retrieval recall."""
    
    REWRITE_PROMPT = """你是一个查询改写助手。将用户的问题改写为更适合文档检索的形式。
规则：
1. 保持原意不变
2. 用正式、标准的企业用语表达
3. 扩展缩写词和简称
4. 返回 JSON: {"rewritten": "改写后文本", "alternatives": ["备选1", "备选2"]}"""

    def __init__(self, ollama_client=None):
        self.client = ollama_client or OllamaClient()
    
    async def rewrite(self, question: str) -> dict:
        """返回 {original, rewritten, alternatives}"""
        response = await self.client.chat(question, system=self.REWRITE_PROMPT)
        # Parse JSON response
        result = json.loads(response)
        return {
            "original": question,
            "rewritten": result["rewritten"],
            "alternatives": result.get("alternatives", []),
        }
```

### 4.3 Retriever 查询改写集成

在 `chat.py` 的 `/completions` 端点中，检索前调用 QueryRewriter：

```python
rewriter = QueryRewriter()
rewrite_result = await rewriter.rewrite(body.question)

# 并行检索：原文 + 改写后文本
context_original = await retriever.retrieve(body.question, ...)
context_rewritten = await retriever.retrieve(rewrite_result["rewritten"], ...)

# 合并且去重
seen = set()
context = []
for r in context_original + context_rewritten:
    if r["chunk_id"] not in seen:
        seen.add(r["chunk_id"])
        context.append(r)
```

---

## 五、前端增强

### 5.1 新页面

| 页面 | 路由 | 核心组件 |
|------|------|---------|
| DashboardPage | `/dashboard` | 统计卡片+图表+TopK问题列表 |
| BatchUploadPage | `/batch-upload` | DropZone 多文件 + 进度跟踪 |

### 5.2 现有页面增强

| 页面 | 新增功能 |
|------|---------|
| DocumentListPage | 标签筛选、批量操作按钮、版本历史入口 |
| KnowledgeBasePage | 仪表盘统计卡片 |
| ChatPage | 查询改写展示（"已为您优化查询 → ..."）、反馈统计入口 |

### 5.3 新组件

| 组件 | 职责 |
|------|------|
| `TagManager.tsx` | 标签创建/编辑/删除 + 颜色选择器 |
| `TagSelector.tsx` | 文档页面上的标签选择多选下拉 |
| `VersionHistory.tsx` | 版本时间线 + diff 对比 + 恢复按钮 |
| `DashboardCard.tsx` | 统计指标卡片（图标+数值+趋势箭头） |
| `TopQuestions.tsx` | 高频问题列表 |
| `BatchProgress.tsx` | 批量任务进度条 + 成功/失败计数 |
| `FeedbackChart.tsx` | 有用/无用饼图（recharts） |

### 5.4 新增依赖（Frontend）

```json
{
  "recharts": "^2.13",         // 仪表盘图表
  "react-diff-viewer": "^3.1",  // 版本对比
  "react-colorful": "^5.6"      // 标签颜色选择器
}
```

### 5.5 新 React Query hooks

| Hook | API 调用 |
|------|---------|
| `useTags()` | `GET /tags` |
| `useCreateTag()` | `POST /tags` |
| `useUpdateTag()` | `PUT /tags/{id}` |
| `useDeleteTag()` | `DELETE /tags/{id}` |
| `useDocumentTags(id)` | `GET /documents/{id}/tags` |
| `useUpdateDocumentTags(id)` | `PUT /documents/{id}/tags` |
| `useDocumentVersions(id)` | `GET /documents/{id}/versions` |
| `useRestoreVersion(id, vid)` | `POST /documents/{id}/versions/{vid}/restore` |
| `useDashboardStats(kbId?)` | `GET /dashboard/stats` |
| `useBatchStatus(id)` | `GET /batch/{id}/status` (轮询) |
| `useFeedbackReport(kbId?)` | `GET /chat/feedback/report` |

---

## 六、查询改写与 Chat API 变更

### 6.1 Chat completions 流程变化

```
Before (Phase 02):                 After (Round 1):
══════════════════                  ════════════════

1. 构建 Retriever                   1. 注入 Retriever (lifespan DI) ✅ 已修复
2. Retriever.retrieve(query)       2. QueryRewriter.rewrite(query)
3. Generator.generate()            3. 并行检索原文 + 改写文本
                                   4. 去重合并 context
                                   5. Generator.generate()
                                   6. SSE 返回 + 附带 rewritten 事件
```

### 6.2 SSE 事件新增

```
event: rewritten
data: {"original": "年假怎么算？", "rewritten": "员工年假如何计算"}

event: chunk
data: {"text": "根据《员工手册》"}

event: references
data: [...]

event: done
data: {"conversation_id": "...", "message_id": "..."}
```

---

## 七、配置文件扩展

### 7.1 新增环境变量

```bash
# ===== Phase 03 Round 1 新增 =====
MAX_VERSIONS=10                    # 每文档最大保留版本数
BATCH_MAX_FILES=50                 # 批量导入最大文件数
REWRITE_ENABLED=true               # 查询改写开关
REWRITE_TEMPERATURE=0.05           # 改写模型温度（低 = 更确定）
DASHBOARD_TOP_QUESTIONS=10         # 高频问题 Top N
```

### 7.2 settings.py 扩展

```python
class Settings(BaseSettings):
    # ... Phase 01/02 已有字段 ...

    # Phase 03 Round 1
    max_versions: int = 10
    batch_max_files: int = 50
    rewrite_enabled: bool = True
    rewrite_temperature: float = 0.05
    dashboard_top_questions: int = 10
```

---

## 八、文件结构（Round 1 新增）

```
src/backend/app/
├── models/
│   ├── tag.py                ★ 新增
│   ├── version.py            ★ 新增
│   └── batch.py              ★ 新增
├── schemas/
│   ├── tag.py                ★ 新增 (Tag/Version/Batch/Dashboard schemas)
│   └── chat.py               ☆ 修改 (RewrittenQuestion)
├── api/v1/
│   ├── tags.py               ★ 新增
│   ├── versions.py           ★ 新增
│   ├── dashboard.py          ★ 新增
│   ├── batch.py              ★ 新增
│   ├── feedback.py           ★ 新增
│   └── chat.py               ☆ 修改 (rewrite endpoint + 检索增强)
├── services/
│   ├── query_rewriter.py     ★ 新增
│   └── batch_service.py      ★ 新增
├── config.py                 ☆ 修改
alembic/versions/
└── 003_phase03_round1.py     ★ 新增

src/frontend/src/
├── pages/
│   ├── DashboardPage.tsx     ★ 新增
│   └── BatchUploadPage.tsx   ★ 新增
├── components/
│   ├── tags/
│   │   ├── TagManager.tsx    ★ 新增
│   │   └── TagSelector.tsx   ★ 新增
│   ├── documents/
│   │   └── VersionHistory.tsx ★ 新增
│   ├── dashboard/
│   │   ├── DashboardCard.tsx ★ 新增
│   │   ├── TopQuestions.tsx  ★ 新增
│   │   └── FeedbackChart.tsx ★ 新增
│   └── batch/
│       └── BatchProgress.tsx ★ 新增
├── hooks/
│   ├── useTags.ts            ★ 新增
│   ├── useVersions.ts        ★ 新增
│   ├── useDashboard.ts       ★ 新增
│   ├── useBatch.ts           ★ 新增
│   └── useFeedback.ts        ★ 新增
├── types/
│   └── index.ts              ☆ 修改 (新增 Tag/Version/Batch/Dashboard 类型)
└── App.tsx                   ☆ 修改 (新增路由)
```

---

## 九、Alembic 迁移

迁移文件 `003_phase03_round1.py` 包含四个新表：
- `tags`
- `document_tags`
- `document_versions`
- `batches`
- `batch_items`

所有表使用 `UUID` 主键兼容 SQLite 测试，`ON DELETE CASCADE` 外键约束。

---

## 十、与现有代码的兼容性

| 关注点 | 策略 |
|--------|------|
| Chat API `/completions` 流式 | 保持现有 SSE 格式，新增 `rewritten` 事件类型（前端可忽略未知事件） |
| 前端 useChat hook | 新增 `rewritten` 事件解析，fallback 到原有逻辑 |
| 文档上传流程 | 上传后仍自动触发 ingestion。若 batch import，batch_service 逐文件调用现有 upload + ingestion |
| 现有 ORM 模型 | 不修改任何现有表结构，仅通过外键关联 |
| 现有测试 | 不修改，所有新功能独立测试 |
| Retriever 接口 | 不改动 `retrieve()` 签名，查询改写在调用层（chat.py）完成 |

---

## 十一、Round 1 不做的内容

| 不做 | 原因 | 何时做 |
|------|------|--------|
| 知识图谱（Neo4j + 实体抽取） | 需要 Neo4j 部署 | Round 2 |
| 钉钉/企业微信集成 | 需要外网 Webhook + Redis | Round 2 |
| Webhook 事件系统 | 需要 Redis 消息队列 | Round 2 |
| 图文混合答案（嵌入图片） | 依赖 RAGFlow 图表提取 | Round 2 |
| 语义去重高频问题 | 复杂度高，先跑通基线 | Round 2 可选 |
| 用户认证/权限 | Phase 04 规划 | Phase 04 |
| realtime 仪表盘（WebSocket） | 当前数据量不需要 | 需要时 |

---

## 十二、验收标准映射

| # | Spec 验收项 | Round 1 覆盖 |
|---|-----------|-------------|
| 1 | 标签管理：创建/编辑/删除，批量打标签 | ✅ 全部 |
| 2 | 版本管理：保留最近 10 版本，可对比和恢复 | ✅ 全部 |
| 3 | 仪表盘：关键指标实时刷新，延迟 ≤5s | ✅ SQL 实时聚合 |
| 4 | 图文答案：表格在答案中正确渲染 | ✅ Markdown 表格 + 前端渲染 |
| 5 | 查询重写：召回率提升 ≥5% | ✅ LLM 并行召回 |
| 6 | 反馈闭环：有用/无用记录 + CSV 导出 | ✅ 全部 |

---

*文档结束。待用户确认后进入 writing-plans → 实现。*
