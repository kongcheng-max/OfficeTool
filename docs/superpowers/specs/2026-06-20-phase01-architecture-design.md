# Phase 01 技术架构设计

---

## 文档信息

| 项目 | 内容 |
|------|------|
| 文档名称 | Phase 01 技术架构设计 |
| 日期 | 2026-06-20 |
| 版本 | V1.0 |
| 关联 Spec | [phase-01-基础搭建.md](../../../specs/phase-01-基础搭建.md) |
| 状态 | 已确认 |

---

## 一、选型决策

| 决策项 | 选择 | 版本要求 | 关键理由 |
|--------|------|---------|---------|
| 解析引擎 | RAGFlow | latest (≥ 0.14) | 20+ 格式覆盖、内置 DeepDoc OCR/版面分析、与需求匹配度最高 |
| 向量数据库 | Milvus | 2.4+ (standalone) | 原生 HNSW 向量索引、与 RAGFlow 兼容、Phase 02 高性能检索基础 |
| 关系数据库 | PostgreSQL | 16 | 成熟稳定、SQLAlchemy 2.0 async 最佳支持 |
| 对象存储 | MinIO | RELEASE.2024+ | S3 兼容、私有化部署、与 RAGFlow 文件存储对接 |
| 后端框架 | FastAPI + SQLAlchemy 2.0 | 0.115+ / 2.0+ | async 原生支持、自动 OpenAPI 文档、RAGFlow Python SDK 同语言栈 |
| 迁移工具 | Alembic | 1.14+ | SQLAlchemy 官方迁移工具、自动生成 revision |
| 反向代理 | Nginx | 1.27+ | 负载均衡（Phase 04 扩展）、静态文件服务 |
| 部署方式 | Docker Compose | v2.30+ | 统一编排、一键启动、扁平单网络 `office-tool` |

---

## 二、Docker Compose 服务拓扑

```
Network: office-tool (bridge, subnet: 172.20.0.0/16)
┌─────────────────────────────────────────────────────────────┐
│                                                             │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐                 │
│  │  Nginx   │  │ FastAPI  │  │  MinIO   │                 │
│  │  :80     │──│  :8000   │  │  :9000   │                 │
│  │          │  │          │  │  :9001   │                 │
│  └────┬─────┘  └────┬─────┘  └──────────┘                 │
│       │             │                                       │
│       │             ├─────────────┐                        │
│       │             │             │                        │
│  ┌────▼─────┐  ┌────▼─────┐  ┌───▼────────┐               │
│  │  (前端)  │  │PostgreSQL │  │  Milvus    │               │
│  │  暂挂    │  │  :5432    │  │  :19530    │               │
│  │          │  │           │  │  :9091     │               │
│  └──────────┘  └───────────┘  └────────────┘               │
│                                                             │
│  ┌─────────────────────────────────────────┐               │
│  │       RAGFlow (profile: ragflow)         │              │
│  │  ┌─────────┐ ┌──────────┐ ┌─────────┐  │               │
│  │  │ragflow  │ │es (内置) │ │mysql    │  │               │
│  │  │ :9380   │ │ :9200    │ │ :3306   │  │               │
│  │  └─────────┘ └──────────┘ └─────────┘  │               │
│  └─────────────────────────────────────────┘               │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

**服务清单**：

| 服务 | 端口 | 依赖 | 启动方式 |
|------|------|------|---------|
| nginx | 80 | fastapi | 默认 |
| fastapi | 8000 | postgres, minio, milvus | 默认 |
| postgres | 5432 | — | 默认 |
| milvus-standalone | 19530, 9091 | etcd, minio | 默认 |
| etcd | 2379 | — | 默认（Milvus 依赖） |
| minio | 9000, 9001 | — | 默认 |
| ragflow-server | 9380 | es, mysql | `--profile ragflow` |
| es (ragflow 内置) | 9200 | — | `--profile ragflow` |
| mysql (ragflow 内置) | 3306 | — | `--profile ragflow` |

**启动命令**：

```bash
# 默认启动（不含 RAGFlow）
docker compose up -d

# 需要解析功能时
docker compose --profile ragflow up -d

# 全量启动
docker compose --profile ragflow up -d
```

---

## 三、数据流设计

```
                         ┌─────────────────┐
                         │   用户/Client    │
                         └────────┬────────┘
                                  │ POST /api/v1/documents/upload
                                  ▼
                         ┌─────────────────┐
                         │     Nginx :80    │
                         └────────┬────────┘
                                  │ proxy_pass → fastapi:8000
                                  ▼
                         ┌─────────────────┐
                         │   FastAPI :8000  │
                         │                  │
                         │  1. 接收文件     │
                         │  2. 存入 MinIO   │───→ ┌─────────┐
                         │  3. 写元数据     │     │  MinIO   │
                         │  4. 调用 RAGFlow │     └─────────┘
                         │  5. 返回状态     │
                         └───┬──────┬──────┘
                             │      │
                    ┌────────┘      └────────┐
                    ▼                        ▼
            ┌─────────────┐          ┌──────────────┐
            │ PostgreSQL  │          │   RAGFlow    │
            │             │          │   :9380      │
            │ 文档元数据   │          │  POST /api/  │
            │ (id,name,   │          │  v1/document │
            │  status,    │          │  /parse      │
            │  path)      │          └──────────────┘
            └─────────────┘
```

**文件存储路径约定**（MinIO Bucket: `documents`）：

```
documents/
├── raw/{document_id}.{ext}              # 原始文件
├── parsed/{document_id}.md             # RAGFlow 解析结果 (Markdown)
└── parsed/{document_id}.json           # RAGFlow 解析结果 (结构化 JSON)
```

---

## 四、API 设计

### 4.1 接口清单

| 方法 | 路径 | 说明 | Phase |
|------|------|------|-------|
| GET | `/api/health` | 健康检查 | 01 |
| POST | `/api/v1/documents/upload` | 上传文档 | 01 |
| GET | `/api/v1/documents/{id}` | 获取文档信息 | 01 |
| GET | `/api/v1/documents/{id}/status` | 获取解析状态 | 01 |

### 4.2 接口规范

**健康检查**：
```
GET /api/health
→ 200 { "status": "ok", "version": "0.1.0", "services": { "postgres": "ok", "minio": "ok", "milvus": "ok" } }
```

**上传文档**：
```
POST /api/v1/documents/upload
Content-Type: multipart/form-data
  file: (binary, required, max 100MB)

→ 201 {
  "document_id": "uuid",
  "filename": "合同.pdf",
  "size": 1024000,
  "status": "pending",
  "created_at": "2026-06-20T10:00:00Z"
}

→ 400 { "error": "INVALID_FORMAT", "message": "不支持的文件格式: .exe" }
→ 413 { "error": "FILE_TOO_LARGE", "message": "文件大小超过 100MB 限制" }
```

**获取文档**：
```
GET /api/v1/documents/{id}
→ 200 {
  "id": "uuid",
  "filename": "合同.pdf",
  "size": 1024000,
  "status": "processing",      // pending | processing | completed | failed
  "progress": 60,
  "created_at": "...",
  "updated_at": "..."
}
```

**获取解析状态**：
```
GET /api/v1/documents/{id}/status
→ 200 {
  "id": "uuid",
  "status": "completed",
  "progress": 100,
  "result": {
    "markdown_url": "/api/v1/documents/{id}/content.md",
    "json_url": "/api/v1/documents/{id}/content.json"
  }
}
```

---

## 五、数据库设计

### 5.1 核心表（Phase 01）

```sql
-- 文档元数据表
CREATE TABLE documents (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    filename    VARCHAR(500) NOT NULL,
    file_type   VARCHAR(20) NOT NULL,        -- pdf, docx, xlsx, etc.
    file_size   BIGINT NOT NULL,             -- bytes
    minio_path  VARCHAR(1000) NOT NULL,       -- raw/{id}.{ext}
    status      VARCHAR(20) NOT NULL DEFAULT 'pending',  -- pending|processing|completed|failed
    progress    INTEGER DEFAULT 0,           -- 0-100
    error_msg   TEXT,                        -- 失败原因
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    updated_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_documents_status ON documents(status);
CREATE INDEX idx_documents_created_at ON documents(created_at DESC);
```

### 5.2 Alembic 迁移策略

- `alembic init alembic` 初始化
- 每次表结构变更：`alembic revision --autogenerate -m "描述"`
- Phase 01 首版迁移：`alembic revision -m "init: documents table"`

---

## 六、目录结构

```
src/backend/
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI 入口、CORS、路由注册
│   ├── config.py               # pydantic-settings 配置管理
│   ├── api/
│   │   ├── __init__.py
│   │   ├── health.py           # GET /api/health
│   │   └── v1/
│   │       ├── __init__.py
│   │       └── documents.py    # 文档上传/状态路由
│   ├── core/
│   │   ├── __init__.py
│   │   ├── database.py         # SQLAlchemy async engine + session factory
│   │   ├── storage.py          # MinIO async client 封装
│   │   └── ragflow.py          # RAGFlow Python SDK 封装
│   ├── models/
│   │   ├── __init__.py
│   │   └── document.py         # Document SQLAlchemy ORM model
│   └── schemas/
│       ├── __init__.py
│       └── document.py         # Pydantic request/response models
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       └── 001_init_documents.py
├── alembic.ini
├── Dockerfile
├── pyproject.toml
├── .env.example
└── tests/
    ├── __init__.py
    ├── conftest.py             # pytest fixtures (async client, test db, mock minio)
    ├── test_health.py
    └── test_documents.py
```

---

## 七、配置管理

### 7.1 环境变量（`.env`）

```bash
# FastAPI
APP_ENV=development
APP_DEBUG=true
SECRET_KEY=change-me-in-production

# PostgreSQL
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=officetool
POSTGRES_USER=officetool
POSTGRES_PASSWORD=change-me

# MinIO
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=change-me
MINIO_BUCKET=documents

# Milvus
MILVUS_HOST=milvus-standalone
MILVUS_PORT=19530

# RAGFlow
RAGFLOW_API_URL=http://ragflow-server:9380
RAGFLOW_API_KEY=
```

### 7.2 pydantic-settings 配置类

```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    app_env: str = "development"
    app_debug: bool = True
    secret_key: str

    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "officetool"
    postgres_user: str = "officetool"
    postgres_password: str

    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str
    minio_bucket: str = "documents"

    milvus_host: str = "milvus-standalone"
    milvus_port: int = 19530

    ragflow_api_url: str = "http://ragflow-server:9380"
    ragflow_api_key: str = ""

    model_config = {"env_file": ".env"}

settings = Settings()
```

---

## 八、Phase 01 范围边界

### ✅ 做

- Docker Compose 一键启动所有服务
- FastAPI 骨架（健康检查 + 文档上传 + 状态查询）
- PostgreSQL 文档元数据表 + Alembic 迁移
- MinIO Bucket 创建 + 文件读写
- RAGFlow SDK 封装 + 端到端解析调用
- 单元测试（pytest + httpx + testcontainers 或 mocking）

### ❌ 不做

| 不做 | 原因 | 何时做 |
|------|------|--------|
| Milvus Cluster 模式 | 单机即可，Phase 01 无向量写入需求 | Phase 04 |
| RAGFlow API 完整封装 | 仅封装 Phase 01 需要的解析调用 | Phase 02 |
| 用户认证（JWT/RBAC） | Phase 01 无安全保障需求 | Phase 04 |
| 前端页面 | Phase 01 只做 API | Phase 02 |
| 分块/向量化/检索/生成 | 属于 RAG 管线 | Phase 02 |
| CI/CD | Phase 01 手动了 | Phase 04 |
| HTTPS/TLS | 内网部署无需 | Phase 04 |
| 监控/Prometheus | Phase 01 规模小 | Phase 04 |

---

## 九、风险提示

| 风险 | 应对 |
|------|------|
| Windows Docker 不支持 `network_mode: host` | 全部使用 bridge 网络 + 端口映射 |
| WSL2 内存限制导致 Milvus 启动失败 | `.wslconfig` 设置 `memory=8GB` |
| RAGFlow 镜像拉取慢 | 提前 `docker pull`，使用国内镜像加速 |
| MinIO + RAGFlow 端口冲突 | Phase 01 MinIO 用 9000/9001，RAGFlow 用内部 MinIO 不暴露 |
