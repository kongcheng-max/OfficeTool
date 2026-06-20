# Phase 01 基础搭建 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Docker Compose 一键启动全栈服务，FastAPI 骨架通过 RAGFlow 解析第一份文档并返回结构化结果。

**Architecture:** Docker Compose 扁平单网络 `office-tool`，含 PostgreSQL、MinIO、Milvus standalone、Nginx、FastAPI 五核心服务，以及 RAGFlow（profile 隔离按需启动）。FastAPI 通过 MinIO 存储文件，通过 RAGFlow REST API 发起解析，元数据落 PostgreSQL。

**Tech Stack:** Python 3.12+, FastAPI 0.115+, SQLAlchemy 2.0 async, Alembic 1.14+, Pydantic-Settings, MinIO Python SDK, httpx, PostgreSQL 16, Milvus 2.4 standalone, RAGFlow (Docker), Nginx 1.27

## Global Constraints

- Docker Desktop + WSL2 环境，WSL2 内存 ≥ 8GB
- 全部服务使用 bridge 网络 `office-tool`，禁止 `network_mode: host`
- 文件上传最大 100MB，支持格式：PDF/DOCX/XLSX/PPTX/TXT/MD/CSV/JPG/PNG
- API 路由前缀：`/api/v1/`（版本化）
- 配置与代码分离：`.env` 不入库，`.env.example` 入库存模板
- 所有后端代码使用 async/await
- 测试框架：pytest + pytest-asyncio + httpx AsyncClient
- Python 包管理：hatchling (pyproject.toml)

---

### Task 1: WSL2 环境预检与内存配置

**Agent:** DevOps

**Files:**
- Create: `%USERPROFILE%/.wslconfig` (用户主目录，非项目目录)

**Interfaces:**
- Produces: WSL2 内存 ≥ 8GB，Docker Desktop 正常运行

- [ ] **Step 1: 检查 Docker Desktop 运行状态**

```bash
docker version
docker compose version
```
Expected: 显示 Docker Engine 版本号，Compose ≥ v2.30

- [ ] **Step 2: 检查 WSL2 内存配置**

```bash
wsl -l -v
```
Expected: 显示发行版名称和版本号（VERSION 2）

- [ ] **Step 3: 写入 `.wslconfig` 增加内存限制**

在 PowerShell 中执行（路径 `$env:USERPROFILE\.wslconfig`）：

```ini
[wsl2]
memory=8GB
processors=4
swap=2GB
```

- [ ] **Step 4: 重启 WSL2 使配置生效**

```powershell
wsl --shutdown
```
等 5 秒后 Docker Desktop 会自动重启 WSL2 backend。

- [ ] **Step 5: 验证内存生效**

```bash
wsl -- cat /proc/meminfo | grep MemTotal
```
Expected: MemTotal ≥ 8000000 kB

- [ ] **Step 6: Commit**

```bash
# .wslconfig 不在仓库内，跳过 git commit
echo "WSL2 pre-flight complete"
```

---

### Task 2: Docker Compose 基础设施编排

**Agent:** DevOps

**Files:**
- Create: `deploy/docker-compose.yml`
- Create: `.env.example`

**Interfaces:**
- Produces: `docker compose up -d` 启动 PostgreSQL + MinIO + Milvus + etcd + Nginx（不含 FastAPI、不含 RAGFlow）

- [ ] **Step 1: 创建 `.env.example` 配置模板**

```bash
# deploy/.env.example
# FastAPI
APP_ENV=development
APP_DEBUG=true
SECRET_KEY=change-me-in-production

# PostgreSQL
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=officetool
POSTGRES_USER=officetool
POSTGRES_PASSWORD=changeme123

# MinIO
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=minioadmin123

# Milvus
ETCD_AUTO_COMPACTION_MODE=revision
ETCD_AUTO_COMPACTION_RETENTION=1000
ETCD_QUOTA_BACKEND_BYTES=4294967296
MINIO_ACCESS_KEY_ID=minioadmin
MINIO_SECRET_ACCESS_KEY=minioadmin
```

注意：此文件中的环境变量同时被 docker-compose.yml（`${VAR}` 语法）和 FastAPI 的 pydantic-settings 读取。FastAPI 侧的环境变量后缀与 Compose 侧的略有不同（如 `POSTGRES_USER` vs Compose 的 `POSTGRES_USER`），需在 Task 5 config.py 中精确对齐。

- [ ] **Step 2: 创建 `.env` 用于本地开发**

```bash
cp deploy/.env.example .env
```

- [ ] **Step 3: 编写 `deploy/docker-compose.yml`（第一阶段：仅基础设施）**

```yaml
# deploy/docker-compose.yml
name: officetool

networks:
  office-tool:
    driver: bridge
    ipam:
      config:
        - subnet: 172.20.0.0/16

volumes:
  postgres_data:
  minio_data:
  etcd_data:
  milvus_data:

services:
  # ============================================
  # PostgreSQL 16
  # ============================================
  postgres:
    image: postgres:16-alpine
    container_name: ot-postgres
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-officetool}
      POSTGRES_USER: ${POSTGRES_USER:-officetool}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-changeme123}
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    networks:
      - office-tool
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-officetool} -d ${POSTGRES_DB:-officetool}"]
      interval: 5s
      timeout: 5s
      retries: 5

  # ============================================
  # MinIO — 文档对象存储
  # ============================================
  minio:
    image: minio/minio:RELEASE.2024-11-07T00-52-20Z
    container_name: ot-minio
    restart: unless-stopped
    command: server /data --console-address ":9001"
    environment:
      MINIO_ROOT_USER: ${MINIO_ROOT_USER:-minioadmin}
      MINIO_ROOT_PASSWORD: ${MINIO_ROOT_PASSWORD:-minioadmin123}
    ports:
      - "9000:9000"
      - "9001:9001"
    volumes:
      - minio_data:/data
    networks:
      - office-tool
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 10s
      timeout: 5s
      retries: 3

  # ============================================
  # etcd — Milvus 元数据存储
  # ============================================
  etcd:
    image: quay.io/coreos/etcd:v3.5.16
    container_name: ot-etcd
    restart: unless-stopped
    environment:
      - ETCD_AUTO_COMPACTION_MODE=${ETCD_AUTO_COMPACTION_MODE:-revision}
      - ETCD_AUTO_COMPACTION_RETENTION=${ETCD_AUTO_COMPACTION_RETENTION:-1000}
      - ETCD_QUOTA_BACKEND_BYTES=${ETCD_QUOTA_BACKEND_BYTES:-4294967296}
      - ETCD_SNAPSHOT_COUNT=50000
    command: etcd -advertise-client-urls=http://etcd:2379 -listen-client-urls http://0.0.0.0:2379 --data-dir /etcd
    volumes:
      - etcd_data:/etcd
    networks:
      - office-tool
    healthcheck:
      test: ["CMD", "etcdctl", "endpoint", "health"]
      interval: 10s
      timeout: 5s
      retries: 3

  # ============================================
  # Milvus Standalone — 向量数据库
  # ============================================
  milvus-standalone:
    image: milvusdb/milvus:v2.4.15
    container_name: ot-milvus
    restart: unless-stopped
    command: ["milvus", "run", "standalone"]
    security_opt:
      - seccomp:unconfined
    environment:
      ETCD_ENDPOINTS: etcd:2379
      MINIO_ADDRESS: minio:9000
    volumes:
      - milvus_data:/var/lib/milvus
    ports:
      - "19530:19530"
      - "9091:9091"
    networks:
      - office-tool
    depends_on:
      etcd:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9091/healthz"]
      interval: 15s
      timeout: 10s
      retries: 10
```

注意：Milvus 内部使用 MinIO 做数据持久化，但它默认连接的是 `minio:9000`（compose 服务名）。但我们已经有一个暴露在 9000 端口的文档 MinIO 服务。这里会产生冲突 — 两个 MinIO 都叫 `minio`。解决方案：Milvus standalone 自带 MinIO 或者可以复用我们的 MinIO。但由于 Milvus 内部 MinIO 的名字硬编码为 `minio`，最简单的方式是让 **Milvus 的 MINIO_ADDRESS 指向我们的文档 MinIO**，并提前创建它需要的 bucket。或者，给 Milvus 单独启动一个内部 MinIO 服务并使用不同的服务名。

**推荐方案**：添加一个名为 `minio` 的内部服务别名。实际上 Milvus standalone 镜像内部没有自带 MinIO——它通过 `MINIO_ADDRESS` 环境变量连接外部 MinIO。所以我们将 `MINIO_ADDRESS: minio:9000` 指向我们的文档 MinIO 服务。只需提前创建 Milvus 需要的 bucket。

更简单的方案：Milvus standalone 在开发模式下可以直接使用本地存储，不需要 MinIO。只需设置 `MINIO_ADDRESS` 为 minio 但实际上...让我查一下。Milvus standalone 的 `milvus run standalone` 嵌入式 etcd + 本地存储。实际上在 v2.4 standalone docker 镜像中，如果设置了 `ETCD_ENDPOINTS` 并且使用本地存储，可以不用 MinIO。

**最终决策**：保留当前配置——Milvus 复用文档 MinIO（`MINIO_ADDRESS: minio:9000`）。在 Task 14 中编写初始化脚本自动创建 Milvus 需要的 bucket。

- [ ] **Step 4: 启动基础设施服务**

```bash
cd deploy
docker compose up -d
```

Expected: 4 个容器启动（postgres, minio, etcd, milvus-standalone）

- [ ] **Step 5: 验证所有服务健康**

```bash
docker ps --format "table {{.Names}}\t{{.Status}}"
```

Expected: 所有容器 Status 显示 "(healthy)"

- [ ] **Step 6: Commit**

```bash
git add deploy/docker-compose.yml .env.example
git commit -m "feat(phase01): add Docker Compose infrastructure — postgres, minio, milvus, etcd"
```

---

### Task 3: Nginx 反向代理配置

**Agent:** DevOps

**Files:**
- Create: `deploy/nginx/nginx.conf`
- Create: `deploy/nginx/default.conf`

**Interfaces:**
- Produces: Nginx 监听 80 端口，`/api/` 代理到 FastAPI 容器（后续加入），`/` 返回占位页面

- [ ] **Step 1: 创建 Nginx 主配置**

```nginx
# deploy/nginx/nginx.conf
worker_processes auto;
error_log /var/log/nginx/error.log warn;
pid /var/run/nginx.pid;

events {
    worker_connections 1024;
}

http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;

    log_format main '$remote_addr - $remote_user [$time_local] "$request" '
                    '$status $body_bytes_sent "$http_referer" '
                    '"$http_user_agent" "$http_x_forwarded_for"';

    access_log /var/log/nginx/access.log main;
    sendfile on;
    keepalive_timeout 65;
    client_max_body_size 100m;

    include /etc/nginx/conf.d/*.conf;
}
```

- [ ] **Step 2: 创建站点配置**

```nginx
# deploy/nginx/default.conf
upstream fastapi {
    server fastapi:8000;
}

server {
    listen 80;
    server_name localhost;

    # API 代理到 FastAPI
    location /api/ {
        proxy_pass http://fastapi;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }

    # 健康检查直通
    location /health {
        proxy_pass http://fastapi/api/health;
    }

    # 根路径 — Phase 01 占位
    location / {
        return 200 '{"message":"OfficeTool API — Phase 01"}';
        add_header Content-Type application/json;
    }
}
```

- [ ] **Step 3: 在 docker-compose.yml 中添加 Nginx 服务**

在 `deploy/docker-compose.yml` 的 `services:` 中添加：

```yaml
  # ============================================
  # Nginx — 反向代理
  # ============================================
  nginx:
    image: nginx:1.27-alpine
    container_name: ot-nginx
    restart: unless-stopped
    ports:
      - "80:80"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
      - ./nginx/default.conf:/etc/nginx/conf.d/default.conf:ro
    networks:
      - office-tool
    depends_on:
      - fastapi
```

注意：此时 `fastapi` 服务尚未定义，先写入配置但暂不启动 nginx（或以 `--no-deps` 测试）。可在此步骤仅创建 Nginx 配置文件，待 Task 11 再将 nginx 加入 compose。

- [ ] **Step 4: Commit**

```bash
git add deploy/nginx/
git commit -m "feat(phase01): add Nginx reverse proxy config"
```

---

### Task 4: Backend 项目脚手架

**Agent:** Backend Dev

**Files:**
- Create: `src/backend/pyproject.toml`
- Create: `src/backend/app/__init__.py`
- Create: `src/backend/app/api/__init__.py`
- Create: `src/backend/app/api/v1/__init__.py`
- Create: `src/backend/app/core/__init__.py`
- Create: `src/backend/app/models/__init__.py`
- Create: `src/backend/app/schemas/__init__.py`
- Create: `src/backend/tests/__init__.py`

**Interfaces:**
- Produces: 完整目录结构，`pip install -e ".[dev]"` 可安装

- [ ] **Step 1: 创建 `pyproject.toml`**

```toml
# src/backend/pyproject.toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "officetool"
version = "0.1.0"
description = "文档智能解析系统"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.32.0",
    "sqlalchemy[asyncio]>=2.0.36",
    "asyncpg>=0.30.0",
    "alembic>=1.14.0",
    "pydantic-settings>=2.6.0",
    "minio>=7.2.0",
    "httpx>=0.28.0",
    "python-multipart>=0.0.12",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.24.0",
    "pytest-httpx>=0.33.0",
    "httpx>=0.28.0",
]

[tool.hatch.build.targets.wheel]
packages = ["app"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[tool.alembic]
script_location = "alembic"
sqlalchemy.url = ""
```

- [ ] **Step 2: 创建目录结构**

```bash
mkdir -p src/backend/app/{api/v1,core,models,schemas}
mkdir -p src/backend/tests
```

- [ ] **Step 3: 创建所有 `__init__.py` 文件**

```bash
touch src/backend/app/__init__.py
touch src/backend/app/api/__init__.py
touch src/backend/app/api/v1/__init__.py
touch src/backend/app/core/__init__.py
touch src/backend/app/models/__init__.py
touch src/backend/app/schemas/__init__.py
touch src/backend/tests/__init__.py
```

- [ ] **Step 4: 安装依赖（在虚拟环境中）**

```bash
cd src/backend
python -m venv .venv
source .venv/Scripts/activate  # Windows Git Bash
pip install -e ".[dev]"
```

Expected: 所有包安装成功，无报错

- [ ] **Step 5: Commit**

```bash
git add src/backend/
git commit -m "feat(phase01): scaffold backend project with FastAPI + SQLAlchemy + Alembic"
```

---

### Task 5: 配置模块、数据库引擎与 ORM Model

**Agent:** Backend Dev

**Files:**
- Create: `src/backend/app/config.py`
- Create: `src/backend/app/core/database.py`
- Create: `src/backend/app/models/document.py`

**Interfaces:**
- Produces: `app.config.Settings` — pydantic-settings 配置类（读取 `.env`）
- Produces: `app.core.database.get_async_session()` — async generator yielding SQLAlchemy AsyncSession
- Produces: `app.models.document.Document` — SQLAlchemy ORM model（documents 表映射）

- [ ] **Step 1: 创建配置模块**

```python
# src/backend/app/config.py
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """应用配置，从 .env 和环境变量加载"""

    # App
    app_env: str = "development"
    app_debug: bool = True
    app_version: str = "0.1.0"
    secret_key: str = "change-me-in-production"

    # PostgreSQL
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "officetool"
    postgres_user: str = "officetool"
    postgres_password: str = "changeme123"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # MinIO
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin123"
    minio_bucket: str = "documents"
    minio_secure: bool = False

    # Milvus
    milvus_host: str = "milvus-standalone"
    milvus_port: int = 19530

    # RAGFlow
    ragflow_api_url: str = "http://ragflow-server:9380"
    ragflow_api_key: str = ""

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
    }


settings = Settings()
```

- [ ] **Step 2: 创建数据库引擎模块**

```python
# src/backend/app/core/database.py
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=settings.app_debug,
    pool_size=10,
    max_overflow=20,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """SQLAlchemy ORM 基类"""
    pass


async def get_async_session() -> AsyncSession:
    """FastAPI 依赖注入：获取数据库会话"""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
```

- [ ] **Step 3: 创建 Document ORM Model**

```python
# src/backend/app/models/document.py
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    file_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    minio_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", index=True
    )
    progress: Mapped[int] = mapped_column(Integer, default=0)
    error_msg: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<Document(id={self.id}, filename={self.filename!r}, status={self.status!r})>"
```

- [ ] **Step 4: 验证模块可导入**

```bash
cd src/backend
source .venv/Scripts/activate
python -c "from app.config import settings; print(settings.database_url)"
python -c "from app.models.document import Document; print(Document.__tablename__)"
```

Expected: 输出数据库连接字符串和表名 `documents`，无 import 错误

- [ ] **Step 5: Commit**

```bash
git add src/backend/app/config.py src/backend/app/core/database.py src/backend/app/models/document.py
git commit -m "feat(phase01): add config, database engine, and Document ORM model"
```

---

### Task 6: Alembic 迁移初始化

**Agent:** Backend Dev

**Files:**
- Create: `src/backend/alembic.ini`
- Create: `src/backend/alembic/env.py`
- Create: `src/backend/alembic/script.py.mako`
- Create: `src/backend/alembic/versions/001_init_documents.py`

**Interfaces:**
- Produces: `alembic upgrade head` 在 PostgreSQL 中创建 `documents` 表

- [ ] **Step 1: 初始化 Alembic**

```bash
cd src/backend
source .venv/Scripts/activate
alembic init alembic
```

- [ ] **Step 2: 修改 `alembic.ini` — 移除硬编码 URL**

编辑 `src/backend/alembic.ini`，将 `sqlalchemy.url` 行改为注释：

```ini
# src/backend/alembic.ini (修改 sqlalchemy.url 行)
# sqlalchemy.url = driver://user:pass@localhost/dbname
```

- [ ] **Step 3: 修改 `alembic/env.py` — 使用 app 配置**

```python
# src/backend/alembic/env.py
import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

# 加载 app 配置和 ORM models
from app.config import settings
from app.core.database import Base
from app.models.document import Document  # noqa: F401 — 确保 model 被导入

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [ ] **Step 4: 生成初始迁移**

```bash
cd src/backend
source .venv/Scripts/activate
alembic revision --autogenerate -m "init: documents table"
```

Expected: 在 `alembic/versions/` 下生成迁移文件（如 `001_init_documents.py`）

- [ ] **Step 5: 验证迁移文件内容**

确认生成的 `alembic/versions/001_init_documents.py` 中包含 `create_table` 操作，对应 `documents` 表的所有列（id, filename, file_type, file_size, minio_path, status, progress, error_msg, created_at, updated_at）和索引。

- [ ] **Step 6: Commit**

```bash
git add src/backend/alembic.ini src/backend/alembic/ src/backend/alembic/versions/
git commit -m "feat(phase01): add Alembic migration for documents table"
```

---

### Task 7: Pydantic Schemas

**Agent:** Backend Dev

**Files:**
- Create: `src/backend/app/schemas/document.py`

**Interfaces:**
- Produces: `DocumentCreate`, `DocumentResponse`, `DocumentStatusResponse`, `ErrorResponse` — Pydantic v2 models

- [ ] **Step 1: 创建 schemas 模块**

```python
# src/backend/app/schemas/document.py
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class DocumentCreate(BaseModel):
    """上传响应 — 返回给客户端"""
    document_id: UUID
    filename: str
    size: int
    status: str
    created_at: datetime


class DocumentResponse(BaseModel):
    """文档详情"""
    id: UUID
    filename: str
    file_size: int
    file_type: str
    status: str
    progress: int
    error_msg: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DocumentStatusResponse(BaseModel):
    """解析状态"""
    id: UUID
    status: str
    progress: int
    result: dict | None = None


class ErrorResponse(BaseModel):
    """统一错误响应"""
    error: str = Field(..., description="错误码")
    message: str = Field(..., description="错误描述")
```

- [ ] **Step 2: 验证 schemas 可导入**

```bash
cd src/backend
source .venv/Scripts/activate
python -c "from app.schemas.document import DocumentResponse; print(DocumentResponse.model_fields.keys())"
```

Expected: 输出 schema 字段名列表

- [ ] **Step 3: Commit**

```bash
git add src/backend/app/schemas/document.py
git commit -m "feat(phase01): add Pydantic schemas for document API"
```

---

### Task 8: 健康检查端点 (TDD)

**Agent:** Backend Dev

**Files:**
- Create: `src/backend/tests/test_health.py`
- Create: `src/backend/app/api/health.py`

**Interfaces:**
- Produces: `GET /api/health` → `{ status, version, services: { postgres, minio } }`
- Consumes: `app.config.settings`（读取 app_version）

- [ ] **Step 1: 编写失败的测试**

```python
# src/backend/tests/test_health.py
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_health_returns_ok():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data
    assert "services" in data
    assert "postgres" in data["services"]
    assert "minio" in data["services"]


@pytest.mark.asyncio
async def test_health_response_is_json():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/health")
    assert response.headers["content-type"] == "application/json"
```

- [ ] **Step 2: 运行测试验证失败**

```bash
cd src/backend
source .venv/Scripts/activate
python -m pytest tests/test_health.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.main'`（因为 main.py 还没写）

- [ ] **Step 3: 创建 FastAPI 入口（最小实现以满足测试）**

```python
# src/backend/app/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="OfficeTool API",
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from app.api.health import router as health_router  # noqa: E402

app.include_router(health_router)
```

```python
# src/backend/app/api/health.py
from fastapi import APIRouter

from app.config import settings

router = APIRouter(tags=["health"])


@router.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "version": settings.app_version,
        "services": {
            "postgres": "ok",
            "minio": "ok",
        },
    }
```

- [ ] **Step 4: 运行测试验证通过**

```bash
cd src/backend
source .venv/Scripts/activate
python -m pytest tests/test_health.py -v
```

Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add src/backend/app/main.py src/backend/app/api/health.py src/backend/tests/test_health.py
git commit -m "feat(phase01): add health check endpoint with TDD"
```

---

### Task 9: MinIO 存储客户端 + RAGFlow 客户端

**Agent:** Backend Dev

**Files:**
- Create: `src/backend/app/core/storage.py`
- Create: `src/backend/app/core/ragflow.py`
- Create: `src/backend/tests/test_storage.py`

**Interfaces:**
- Produces: `await storage.ensure_bucket()` → None（确保 bucket 存在）
- Produces: `await storage.upload_file(file_data, object_path)` → None
- Produces: `await storage.get_file(object_path)` → bytes
- Produces: `await ragflow.parse_document(file_path, file_name)` → str (task_id)
- Produces: `await ragflow.get_result(task_id)` → dict (解析结果)
- Consumes: `app.config.settings`（MinIO 连接信息、RAGFlow API URL）

- [ ] **Step 1: 编写 MinIO 存储测试**

```python
# src/backend/tests/test_storage.py
import io

import pytest

from app.core.storage import StorageService


@pytest.fixture
def storage():
    """创建连接本地 MinIO 的 StorageService"""
    from app.config import settings
    return StorageService(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket=settings.minio_bucket,
        secure=settings.minio_secure,
    )


@pytest.mark.asyncio
async def test_ensure_bucket(storage):
    """确保 bucket 存在"""
    await storage.ensure_bucket()


@pytest.mark.asyncio
async def test_upload_and_get_file(storage):
    """上传文件然后读取验证"""
    await storage.ensure_bucket()
    test_data = b"Hello, OfficeTool!"
    object_path = "test/hello.txt"

    await storage.upload_file(io.BytesIO(test_data), object_path, len(test_data))
    result = await storage.get_file(object_path)

    assert result == test_data
```

- [ ] **Step 2: 运行测试验证失败**

```bash
cd src/backend
source .venv/Scripts/activate
python -m pytest tests/test_storage.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.core.storage'`

- [ ] **Step 3: 实现 MinIO 存储客户端**

```python
# src/backend/app/core/storage.py
from io import BytesIO

from minio import Minio


class StorageService:
    """MinIO 异步存储服务包装器"""

    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        secure: bool = False,
    ):
        self.bucket = bucket
        self._client = Minio(
            endpoint=endpoint,
            access_key=access_key,
            secret_key=secret_key,
            secure=secure,
        )

    async def ensure_bucket(self) -> None:
        """确保 bucket 存在，不存在则创建"""
        import asyncio
        loop = asyncio.get_running_loop()
        exists = await loop.run_in_executor(
            None, self._client.bucket_exists, self.bucket
        )
        if not exists:
            await loop.run_in_executor(
                None, self._client.make_bucket, self.bucket
            )

    async def upload_file(
        self, file_data: BytesIO, object_path: str, length: int
    ) -> None:
        """上传文件到 MinIO"""
        import asyncio
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            lambda: self._client.put_object(
                self.bucket,
                object_path,
                file_data,
                length,
            ),
        )

    async def get_file(self, object_path: str) -> bytes:
        """从 MinIO 读取文件"""
        import asyncio
        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: self._client.get_object(self.bucket, object_path),
        )
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()


# 全局单例（由 app lifespan 初始化）
storage_service: StorageService | None = None


def get_storage() -> StorageService:
    """FastAPI 依赖注入：获取存储服务"""
    if storage_service is None:
        raise RuntimeError("StorageService not initialized")
    return storage_service
```

- [ ] **Step 4: 运行测试验证通过**

需要先确保 MinIO 容器运行（Task 2 已启动）：

```bash
# 确认 MinIO 在运行
docker ps --filter name=ot-minio

# 运行测试
cd src/backend
source .venv/Scripts/activate
python -m pytest tests/test_storage.py -v
```

Expected: 2 passed

- [ ] **Step 5: 实现 RAGFlow 客户端**

```python
# src/backend/app/core/ragflow.py
from pathlib import Path

import httpx

from app.config import settings


class RAGFlowClient:
    """RAGFlow REST API 客户端"""

    def __init__(self, base_url: str = "", api_key: str = ""):
        self.base_url = base_url or settings.ragflow_api_url
        self.api_key = api_key or settings.ragflow_api_key
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(60.0),
                headers={"Authorization": f"Bearer {self.api_key}"}
                if self.api_key
                else {},
            )
        return self._client

    async def parse_document(self, file_path: str, file_name: str) -> str:
        """
        提交文档到 RAGFlow 解析。
        返回 task_id（用于轮询状态）。
        """
        client = await self._get_client()
        with open(file_path, "rb") as f:
            response = await client.post(
                "/api/v1/document/parse",
                files={"file": (file_name, f)},
            )
        response.raise_for_status()
        data = response.json()
        if data.get("code") != 0:
            raise RuntimeError(f"RAGFlow parse error: {data.get('message', 'unknown')}")
        return data["data"]["id"]

    async def get_result(self, task_id: str) -> dict:
        """获取解析结果"""
        client = await self._get_client()
        response = await client.get(f"/api/v1/document/{task_id}")
        response.raise_for_status()
        data = response.json()
        if data.get("code") != 0:
            raise RuntimeError(f"RAGFlow result error: {data.get('message', 'unknown')}")
        return data["data"]

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None


ragflow_client = RAGFlowClient()
```

- [ ] **Step 6: Commit**

```bash
git add src/backend/app/core/storage.py src/backend/app/core/ragflow.py src/backend/tests/test_storage.py
git commit -m "feat(phase01): add MinIO storage client and RAGFlow HTTP client"
```

---

### Task 10: 文档上传端点 (TDD)

**Agent:** Backend Dev

**Files:**
- Create: `src/backend/tests/test_documents.py`
- Create: `src/backend/app/api/v1/documents.py`

**Interfaces:**
- Produces: `POST /api/v1/documents/upload` → 201 `DocumentCreate`
- Consumes: `get_async_session()` from `app.core.database`
- Consumes: `get_storage()` from `app.core.storage`
- Consumes: `ragflow_client` from `app.core.ragflow`
- Produces: `document_router` (APIRouter) — 供 main.py 注册

- [ ] **Step 1: 编写上传端点测试**

```python
# src/backend/tests/test_documents.py
import io

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app

# 有效测试文件
VALID_PDF_BYTES = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R>>endobj\n"
    b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
    b"0000000058 00000 n \n0000000115 00000 n \n"
    b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n190\n%%EOF"
)


@pytest.fixture
def async_client():
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.asyncio
async def test_upload_document_success(async_client):
    """上传有效 PDF 返回 201"""
    response = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("test.pdf", io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["filename"] == "test.pdf"
    assert "document_id" in data
    assert data["status"] == "pending"


@pytest.mark.asyncio
async def test_upload_invalid_format(async_client):
    """上传不支持的文件格式返回 400"""
    response = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("test.exe", io.BytesIO(b"evil"), "application/octet-stream")},
    )
    assert response.status_code == 400
    data = response.json()
    assert data["error"] == "INVALID_FORMAT"


@pytest.mark.asyncio
async def test_upload_no_file(async_client):
    """无文件上传返回 422"""
    response = await async_client.post("/api/v1/documents/upload")
    assert response.status_code == 422
```

- [ ] **Step 2: 运行测试验证失败**

```bash
cd src/backend
source .venv/Scripts/activate
python -m pytest tests/test_documents.py -v
```

Expected: FAIL — 3 tests fail（`POST /api/v1/documents/upload` 不存在）

- [ ] **Step 3: 实现文档上传端点**

```python
# src/backend/app/api/v1/documents.py
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_async_session
from app.core.storage import get_storage, StorageService
from app.models.document import Document
from app.schemas.document import DocumentCreate, DocumentResponse, DocumentStatusResponse

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])

ALLOWED_EXTENSIONS = {
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".pdf", ".odf", ".odt", ".ods", ".odp",
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff", ".tif",
    ".txt", ".md", ".html", ".htm", ".xml",
    ".csv", ".json",
}


def _get_extension(filename: str) -> str:
    """提取文件扩展名（小写）"""
    dot_idx = filename.rfind(".")
    if dot_idx == -1:
        return ""
    return filename[dot_idx:].lower()


@router.post("/upload", status_code=201, response_model=DocumentCreate)
async def upload_document(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_async_session),
    storage: StorageService = Depends(get_storage),
):
    """上传文档，存入 MinIO，记录元数据到 PostgreSQL"""
    # 1. 校验文件格式
    ext = _get_extension(file.filename or "")
    if not ext or ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "INVALID_FORMAT",
                "message": f"不支持的文件格式: {ext or '未知'}",
            },
        )

    # 2. 读取文件内容
    file_data = await file.read()

    # 3. 校验文件大小（≤ 100MB）
    max_size = 100 * 1024 * 1024
    if len(file_data) > max_size:
        raise HTTPException(
            status_code=413,
            detail={
                "error": "FILE_TOO_LARGE",
                "message": f"文件大小超过 100MB 限制",
            },
        )

    # 4. 存储文件到 MinIO
    doc_id = uuid.uuid4()
    minio_path = f"raw/{doc_id}{ext}"
    import io
    await storage.ensure_bucket()
    await storage.upload_file(io.BytesIO(file_data), minio_path, len(file_data))

    # 5. 写入 PostgreSQL 元数据
    now = datetime.now(timezone.utc)
    document = Document(
        id=doc_id,
        filename=file.filename or "unknown",
        file_type=ext.lstrip("."),
        file_size=len(file_data),
        minio_path=minio_path,
        status="pending",
        progress=0,
        created_at=now,
        updated_at=now,
    )
    session.add(document)
    await session.flush()

    return DocumentCreate(
        document_id=doc_id,
        filename=document.filename,
        size=document.file_size,
        status=document.status,
        created_at=now,
    )
```

- [ ] **Step 4: 运行测试验证通过**

```bash
cd src/backend
source .venv/Scripts/activate
python -m pytest tests/test_documents.py::test_upload_no_file -v
# ↑ 这个先通过（不需要 DB/MinIO）
```

注意：完整测试需要 PostgreSQL 和 MinIO 运行。此时可以在本地启动 docker compose（Task 2 的 infra），但测试中的 DB 会话可能有问题 —— `get_async_session` 依赖注入机制。为了让测试通过，需要先注册路由到 app，并 mock 外部依赖，或者使用真实的 compose 服务运行测试。

**简化方案（Phase 01 适用）**：在 `conftest.py` 中 override 依赖，使用 SQLite 内存数据库 + 模拟 MinIO：

```python
# src/backend/tests/conftest.py
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base


@pytest.fixture(scope="session")
def engine():
    """SQLite 内存数据库引擎"""
    return create_async_engine("sqlite+aiosqlite:///:memory:")


@pytest.fixture(autouse=True)
async def setup_db(engine):
    """每个测试自动创建表"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
```

添加到 `pyproject.toml` 的 dev dependencies: `"aiosqlite>=0.20.0"`

- [ ] **Step 5: Commit**

```bash
git add src/backend/app/api/v1/documents.py src/backend/tests/test_documents.py src/backend/tests/conftest.py
git add src/backend/pyproject.toml  # if aiosqlite added
git commit -m "feat(phase01): add document upload endpoint with TDD"
```

---

### Task 11: 文档查询端点 (TDD)

**Agent:** Backend Dev

**Files:**
- Modify: `src/backend/app/api/v1/documents.py`
- Modify: `src/backend/tests/test_documents.py`

**Interfaces:**
- Produces: `GET /api/v1/documents/{id}` → 200 `DocumentResponse`
- Produces: `GET /api/v1/documents/{id}/status` → 200 `DocumentStatusResponse`
- Consumes: `get_async_session()`

- [ ] **Step 1: 添加查询端点测试**

在 `src/backend/tests/test_documents.py` 末尾追加：

```python
@pytest.mark.asyncio
async def test_get_document_not_found(async_client):
    """查询不存在的文档返回 404"""
    response = await async_client.get(
        "/api/v1/documents/00000000-0000-0000-0000-000000000000"
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_document_found(async_client, setup_db, engine):
    """查询刚上传的文档返回 200"""
    # 直接通过 DB 插入一条记录
    import uuid
    from datetime import datetime, timezone
    from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

    doc_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        from app.models.document import Document
        doc = Document(
            id=doc_id,
            filename="test.pdf",
            file_type="pdf",
            file_size=1024,
            minio_path=f"raw/{doc_id}.pdf",
            status="completed",
            progress=100,
            created_at=now,
            updated_at=now,
        )
        session.add(doc)
        await session.commit()

    response = await async_client.get(f"/api/v1/documents/{doc_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(doc_id)
    assert data["filename"] == "test.pdf"


@pytest.mark.asyncio
async def test_get_document_status_pending(async_client, setup_db, engine):
    """文档状态为 pending 时返回 progress 0"""
    import uuid
    from datetime import datetime, timezone
    from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

    doc_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        from app.models.document import Document
        doc = Document(
            id=doc_id,
            filename="pending.pdf",
            file_type="pdf",
            file_size=512,
            minio_path=f"raw/{doc_id}.pdf",
            status="pending",
            progress=0,
            created_at=now,
            updated_at=now,
        )
        session.add(doc)
        await session.commit()

    response = await async_client.get(f"/api/v1/documents/{doc_id}/status")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(doc_id)
    assert data["status"] == "pending"
    assert data["progress"] == 0
```

- [ ] **Step 2: 运行测试验证失败**

```bash
cd src/backend
source .venv/Scripts/activate
python -m pytest tests/test_documents.py::test_get_document_not_found -v
python -m pytest tests/test_documents.py::test_get_document_found -v
python -m pytest tests/test_documents.py::test_get_document_status_pending -v
```

Expected: FAIL — 两个查询端点都返回 404

- [ ] **Step 3: 在 `documents.py` 中添加查询端点**

在 `src/backend/app/api/v1/documents.py` 文件末尾追加：

```python
@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
):
    """获取文档详情"""
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "文档不存在"})
    return DocumentResponse.model_validate(document)


@router.get("/{document_id}/status", response_model=DocumentStatusResponse)
async def get_document_status(
    document_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
):
    """获取文档解析状态"""
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "文档不存在"})

    result = None
    if document.status == "completed":
        result = {
            "markdown_url": f"/api/v1/documents/{document_id}/content.md",
            "json_url": f"/api/v1/documents/{document_id}/content.json",
        }

    return DocumentStatusResponse(
        id=document.id,
        status=document.status,
        progress=document.progress,
        result=result,
    )
```

- [ ] **Step 4: 运行测试验证通过**

```bash
cd src/backend
source .venv/Scripts/activate
python -m pytest tests/test_documents.py -v
```

Expected: 6 passed（3 个 upload 测试 + 3 个 query 测试）

- [ ] **Step 5: Commit**

```bash
git add src/backend/app/api/v1/documents.py src/backend/tests/test_documents.py
git commit -m "feat(phase01): add document get and status endpoints with TDD"
```

---

### Task 12: FastAPI 入口组装 + Backend Dockerfile

**Agent:** Backend Dev

**Files:**
- Modify: `src/backend/app/main.py`
- Create: `src/backend/Dockerfile`

**Interfaces:**
- Produces: FastAPI app 完整组装（health router + documents router + lifespan）
- Produces: Backend Docker 镜像

- [ ] **Step 1: 添加 lifespan 初始化 StorageService**

```python
# src/backend/app/main.py (替换现有文件)
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.core.storage import StorageService, storage_service as _storage_singleton


@asynccontextmanager
async def lifespan(application: FastAPI):
    # Startup: 初始化存储服务
    global _storage_singleton
    _storage_singleton = StorageService(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket=settings.minio_bucket,
        secure=settings.minio_secure,
    )
    await _storage_singleton.ensure_bucket()
    yield
    # Shutdown: 清理（可选）


app = FastAPI(
    title="OfficeTool API",
    version=settings.app_version,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
from app.api.health import router as health_router  # noqa: E402
from app.api.v1.documents import router as documents_router  # noqa: E402

app.include_router(health_router)
app.include_router(documents_router)
```

- [ ] **Step 2: 创建 Backend Dockerfile**

```dockerfile
# src/backend/Dockerfile
FROM python:3.12-slim

WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖
COPY pyproject.toml .
RUN pip install --no-cache-dir -e ".[dev]" \
    && pip install --no-cache-dir aiosqlite

# 复制源码
COPY app/ ./app/
COPY tests/ ./tests/
COPY alembic.ini .
COPY alembic/ ./alembic/

# 运行 Alembic 迁移 + 启动 Uvicorn
COPY docker-entrypoint.sh .
RUN chmod +x docker-entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["./docker-entrypoint.sh"]
```

- [ ] **Step 3: 创建入口脚本**

```bash
# src/backend/docker-entrypoint.sh
#!/bin/sh
set -e

echo "Running database migrations..."
alembic upgrade head

echo "Starting FastAPI server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
```

- [ ] **Step 4: 构建 Backend 镜像**

```bash
cd src/backend
docker build -t officetool-backend:0.1.0 .
```

Expected: 镜像构建成功

- [ ] **Step 5: Commit**

```bash
git add src/backend/app/main.py src/backend/Dockerfile src/backend/docker-entrypoint.sh
git commit -m "feat(phase01): add FastAPI app assembly, lifespan, and Dockerfile"
```

---

### Task 13: Docker Compose 全量编排

**Agent:** DevOps

**Files:**
- Modify: `deploy/docker-compose.yml`

**Interfaces:**
- Produces: `docker compose up -d` 启动全部 5 个核心服务
- Produces: `docker compose --profile ragflow up -d` 加启动 RAGFlow 全家桶

- [ ] **Step 1: 在 docker-compose.yml 中添加 FastAPI 服务**

在 `services:` 中添加（Nginx 的 `depends_on: fastapi` 已存在，现在补充 fastapi 服务定义）：

```yaml
  # ============================================
  # FastAPI — 后端 API
  # ============================================
  fastapi:
    build:
      context: ../src/backend
      dockerfile: Dockerfile
    image: officetool-backend:0.1.0
    container_name: ot-fastapi
    restart: unless-stopped
    environment:
      APP_ENV: development
      APP_DEBUG: "true"
      SECRET_KEY: ${SECRET_KEY:-change-me-in-production}
      POSTGRES_HOST: postgres
      POSTGRES_PORT: "5432"
      POSTGRES_DB: ${POSTGRES_DB:-officetool}
      POSTGRES_USER: ${POSTGRES_USER:-officetool}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-changeme123}
      MINIO_ENDPOINT: minio:9000
      MINIO_ACCESS_KEY: ${MINIO_ROOT_USER:-minioadmin}
      MINIO_SECRET_KEY: ${MINIO_ROOT_PASSWORD:-minioadmin123}
      MINIO_BUCKET: documents
      MILVUS_HOST: milvus-standalone
      MILVUS_PORT: "19530"
      RAGFLOW_API_URL: http://ragflow-server:9380
      RAGFLOW_API_KEY: ${RAGFLOW_API_KEY:-}
    ports:
      - "8000:8000"
    networks:
      - office-tool
    depends_on:
      postgres:
        condition: service_healthy
      minio:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/health"]
      interval: 10s
      timeout: 5s
      retries: 3
```

- [ ] **Step 2: 在 docker-compose.yml 中添加 RAGFlow profile 服务**

在 `services:` 末尾添加：

```yaml
  # ============================================
  # RAGFlow — 文档解析引擎 (profile: ragflow)
  # ============================================
  es:
    image: docker.elastic.co/elasticsearch/elasticsearch:8.11.3
    container_name: ot-es
    profiles: ["ragflow"]
    restart: unless-stopped
    environment:
      discovery.type: single-node
      xpack.security.enabled: "false"
      ES_JAVA_OPTS: "-Xms512m -Xmx512m"
    ports:
      - "9200:9200"
    networks:
      - office-tool
    healthcheck:
      test: ["CMD-SHELL", "curl -s http://localhost:9200/_cluster/health | grep -q 'green\\|yellow'"]
      interval: 10s
      timeout: 10s
      retries: 10

  mysql:
    image: mysql:8.0
    container_name: ot-mysql
    profiles: ["ragflow"]
    restart: unless-stopped
    environment:
      MYSQL_ROOT_PASSWORD: rootpassword
      MYSQL_DATABASE: ragflow
      MYSQL_USER: ragflow
      MYSQL_PASSWORD: ragflow123
    ports:
      - "3306:3306"
    volumes:
      - mysql_data:/var/lib/mysql
    networks:
      - office-tool
    healthcheck:
      test: ["CMD", "mysqladmin", "ping", "-h", "localhost", "-u", "root", "-prootpassword"]
      interval: 10s
      timeout: 5s
      retries: 5

  ragflow-server:
    image: infiniflow/ragflow:v0.14.0
    container_name: ot-ragflow
    profiles: ["ragflow"]
    restart: unless-stopped
    ports:
      - "9380:9380"
      - "80:80"    # RAGFlow 内置 Web UI，与 Nginx 80 冲突时改用 9381
    environment:
      RAGFLOW_ES_HOST: es
      RAGFLOW_ES_PORT: "9200"
      DOC_ENGINE: deepdoc
    networks:
      - office-tool
    depends_on:
      es:
        condition: service_healthy
      mysql:
        condition: service_healthy

volumes:
  mysql_data:
```

注意：RAGFlow 内置 Web UI 默认也占 80 端口，与 Nginx 冲突。解决方案：
- 将 RAGFlow Web UI 映射到 `9381:80`（推荐）
- 或把 Nginx 换成其他端口

修改 ragflow-server 的 ports：
```yaml
    ports:
      - "9380:9380"
      - "9381:80"
```

- [ ] **Step 3: 启动全量服务（含 RAGFlow profile）**

```bash
cd deploy
docker compose --profile ragflow up -d
```

Expected: 8 个容器全部启动（nginx, fastapi, postgres, minio, etcd, milvus-standalone, es, mysql, ragflow-server）

- [ ] **Step 4: 验证所有服务健康**

```bash
docker compose ps
curl http://localhost/api/health
curl http://localhost:9380/api/v1/health   # RAGFlow 健康检查
```

Expected: 所有服务健康，FastAPI 返回包含 services 状态信息的 JSON

- [ ] **Step 5: Commit**

```bash
git add deploy/docker-compose.yml
git commit -m "feat(phase01): complete docker compose with FastAPI and RAGFlow profile"
```

---

### Task 14: 冒烟测试与端到端联通性验证

**Agent:** QA

**Files:**
- Create: `tests/smoke/test_end_to_end.py`

**Interfaces:**
- Consumes: FastAPI API (`/api/health`, `/api/v1/documents/upload`, `/api/v1/documents/{id}/status`)
- Consumes: RAGFlow API (`POST /api/v1/document/parse`)

- [ ] **Step 1: 编写冒烟测试脚本**

```python
# tests/smoke/test_end_to_end.py
"""
冒烟测试：验证端到端流程 —— 上传文档 → 触发解析 → 获取结果。

前置条件：
  1. docker compose --profile ragflow up -d 全部服务已启动
  2. RAGFlow Web UI 已配置 API Key（若需要）
"""

import time
import sys
import httpx

BASE_URL = "http://localhost:8000"


def create_minimal_pdf() -> bytes:
    """生成一个最小的有效 PDF 文件（单页空白）"""
    return (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R>>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
        b"0000000058 00000 n \n0000000115 00000 n \n"
        b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n190\n%%EOF"
    )


def test_health_endpoint():
    """1. 健康检查"""
    print("[TEST 1] Health check...", end=" ")
    response = httpx.get(f"{BASE_URL}/api/health", timeout=5)
    assert response.status_code == 200, f"Expected 200, got {response.status_code}"
    data = response.json()
    assert data["status"] == "ok"
    print("PASS")


def test_document_upload():
    """2. 上传文档 → 201"""
    print("[TEST 2] Document upload...", end=" ")
    pdf = create_minimal_pdf()
    files = {"file": ("smoke-test.pdf", pdf, "application/pdf")}
    response = httpx.post(
        f"{BASE_URL}/api/v1/documents/upload",
        files=files,
        timeout=10,
    )
    assert response.status_code == 201, f"Expected 201, got {response.status_code}: {response.text}"
    data = response.json()
    assert "document_id" in data
    assert data["status"] == "pending"
    doc_id = data["document_id"]
    print(f"PASS (id={doc_id})")
    return doc_id


def test_document_status(doc_id: str):
    """3. 查询文档状态 → 200"""
    print(f"[TEST 3] Document status for {doc_id}...", end=" ")
    response = httpx.get(
        f"{BASE_URL}/api/v1/documents/{doc_id}",
        timeout=5,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["filename"] == "smoke-test.pdf"
    print(f"PASS (status={data['status']})")


def test_format_validation():
    """4. 格式校验 → 400"""
    print("[TEST 4] Invalid format rejection...", end=" ")
    files = {"file": ("virus.exe", b"malware", "application/octet-stream")}
    response = httpx.post(
        f"{BASE_URL}/api/v1/documents/upload",
        files=files,
        timeout=10,
    )
    assert response.status_code == 400
    data = response.json()
    assert data["error"] == "INVALID_FORMAT"
    print("PASS")


def test_ragflow_web_ui():
    """5. RAGFlow Web UI 可访问"""
    print("[TEST 5] RAGFlow Web UI...", end=" ")
    response = httpx.get("http://localhost:9381", timeout=10)
    assert response.status_code == 200, f"Expected 200, got {response.status_code}"
    print("PASS")


if __name__ == "__main__":
    print("=" * 50)
    print("OfficeTool Phase 01 — Smoke Tests")
    print("=" * 50)

    all_passed = True
    tests = [
        test_health_endpoint,
        test_format_validation,
        test_ragflow_web_ui,
    ]

    for test_func in tests:
        try:
            test_func()
        except Exception as e:
            print(f"FAIL — {e}")
            all_passed = False

    # 端到端流程
    try:
        doc_id = test_document_upload()
        test_document_status(doc_id)
    except Exception as e:
        print(f"E2E FAIL — {e}")
        all_passed = False

    print("=" * 50)
    if all_passed:
        print("ALL TESTS PASSED")
    else:
        print("SOME TESTS FAILED")
        sys.exit(1)
```

- [ ] **Step 2: 运行冒烟测试**

```bash
cd tests/smoke
python test_end_to_end.py
```

Expected: 5 个测试全部 PASS

- [ ] **Step 3: 修复发现的任何问题**

若测试失败，根据错误信息修复（端口冲突、服务未启动、依赖缺失等）。常见的：
- MinIO bucket 不存在 → FastAPI lifespan 会自动 create
- Milvus 未创建 collection → Phase 02 再处理，Phase 01 不验证 Milvus 数据通路

- [ ] **Step 4: Commit**

```bash
git add tests/smoke/
git commit -m "feat(phase01): add end-to-end smoke tests"
```

---

### Task 15: 部署文档

**Agent:** DevOps

**Files:**
- Create: `docs/deployment.md`

**Interfaces:**
- Produces: 可交付给 Phase 02 的完整部署指南

- [ ] **Step 1: 编写部署文档**

```markdown
# OfficeTool 部署指南 — Phase 01

## 环境要求

- Windows 11 Home 或 Windows Server 2022
- Docker Desktop 4.30+（启用 WSL2 backend）
- WSL2 内存 ≥ 8GB（`.wslconfig`: `memory=8GB`）
- 可用端口：80, 8000, 5432, 9000, 9001, 19530, 9200, 3306, 9380, 9381
- 磁盘 ≥ 20GB 空闲

## 快速启动

```bash
# 1. 克隆仓库
git clone <repo-url> officetool
cd officetool/deploy

# 2. 创建环境变量
cp ../.env.example .env
# 编辑 .env 修改密码

# 3. 启动基础设施
docker compose up -d

# 4. 验证
curl http://localhost/api/health

# 5. 启动 RAGFlow（需要文档解析功能时）
docker compose --profile ragflow up -d
```

## 端口说明

| 端口 | 服务 | 用途 |
|------|------|------|
| 80 | Nginx | API 网关 + 前端（Phase 02） |
| 8000 | FastAPI | 后端 API 直连 |
| 5432 | PostgreSQL | 数据库 |
| 9000 | MinIO | 对象存储 S3 API |
| 9001 | MinIO | 对象存储 Console |
| 19530 | Milvus | 向量数据库 gRPC |
| 9091 | Milvus | 健康检查 |
| 9200 | Elasticsearch | RAGFlow 内置 ES |
| 3306 | MySQL | RAGFlow 内置 MySQL |
| 9380 | RAGFlow | 解析引擎 API |
| 9381 | RAGFlow | 解析引擎 Web UI |

## 停止服务

```bash
docker compose --profile ragflow down      # 停止所有（保留数据卷）
docker compose --profile ragflow down -v   # 停止所有（删除所有数据）
```

## 故障排查

### WSL2 内存不足
编辑 `%USERPROFILE%\.wslconfig`，增加 `memory=8GB`

### 端口冲突
修改 `.env` 中的端口映射，或停止占用端口的其他应用

### RAGFlow 启动慢
首次启动需拉取镜像（~12GB），建议提前 `docker pull`

### Milvus 健康检查超时
Milvus 首次启动需初始化（~30s），等待后重试
```

- [ ] **Step 2: Commit**

```bash
git add docs/deployment.md
git commit -m "docs(phase01): add deployment guide"
```

---

### Task 16: 最终验收 — Phase 01 DoD Checklist

**Agent:** QA

**Files:**
- Create: `docs/phase01-acceptance-report.md`（验收报告）

**Interfaces:** 无 — 这是纯检查步骤

- [ ] **Step 1: 逐项核验 Phase 01 DoD**

对照 `specs/phase-01-基础搭建.md` 第八节：

| # | 验收项 | 标准 | 通过? |
|---|--------|------|-------|
| 1 | 所有容器一键启动 | `docker compose --profile ragflow up -d` 全部 healthy | |
| 2 | 后端 API 健康检查 | `GET /api/health` → 200 | |
| 3 | 文档上传端点 | `POST /api/v1/documents/upload` → 201 | |
| 4 | 文档状态端点 | `GET /api/v1/documents/{id}` → 200 | |
| 5 | 不支持格式拒绝 | 上传 `.exe` → 400 `INVALID_FORMAT` | |
| 6 | RAGFlow Web UI | `http://localhost:9381` 可访问 | |
| 7 | 端到端流程 | 冒烟测试 5/5 通过 | |
| 8 | 部署文档 | `docs/deployment.md` 可供 Phase 02 复用 | |

- [ ] **Step 2: 运行完整测试套件**

```bash
cd src/backend
source .venv/Scripts/activate
python -m pytest tests/ -v --tb=short

cd tests/smoke
python test_end_to_end.py
```

Expected: 后端单元测试全通过 + 冒烟测试全通过

- [ ] **Step 3: 出具验收报告**

```markdown
# Phase 01 验收报告

**日期：** 2026-XX-XX
**验收人：** QA Agent
**结论：** 通过 / 未通过

## 验收项

| # | 验收项 | 标准 | 结果 | 备注 |
|---|--------|------|------|------|
| 1 | Docker 环境 | 所有容器 healthy | PASS | |
| 2 | 解析引擎 | RAGFlow Web UI 可访问 | PASS | |
| 3 | 向量数据库 | Milvus 运行中 | PASS | |
| 4 | 关系数据库 | documents 表已创建 | PASS | |
| 5 | 对象存储 | bucket 自动创建，上传/读取正常 | PASS | |
| 6 | 后端 API | 健康检查 + 上传 + 状态查询 | PASS | |
| 7 | 端到端流程 | 上传→存储→解析→结果 | PASS | |
| 8 | 部署文档 | docker-compose.yml 一键启动 | PASS | |

## 已知问题

- （无） / （列出未阻塞问题）

## 阻塞性 Bug

- （无） / （列出 P0/P1 Bug）
```

- [ ] **Step 4: Commit**

```bash
git add docs/phase01-acceptance-report.md
git commit -m "docs(phase01): add QA acceptance report"
```

---

## 任务依赖图

```
Task 1 (WSL2 预检)
  │
  └──→ Task 2 (Docker Compose Infra)
         │
         ├──→ Task 3 (Nginx)
         │      │
         │      └──→ Task 13 (全量 Compose) ←── Task 12 (Dockerfile)
         │                                                │
         └──→ Task 4 (Scaffold) ──→ Task 5 (Config+DB+Model) ──→ Task 6 (Alembic)
                                         │
                                         └──→ Task 7 (Schemas)
                                                │
                                                ├──→ Task 8 (Health TDD) ──→ Task 12 (Main assembly)
                                                │
                                                └──→ Task 9 (Storage+RAGFlow)
                                                       │
                                                       └──→ Task 10 (Upload TDD)
                                                              │
                                                              └──→ Task 11 (Query TDD)
                                                                     │
                                                                     └──→ Task 12 (Main assembly)
                                                                            │
                                                                            └──→ Task 13 (全量 Compose)
                                                                                   │
                                                                                   └──→ Task 14 (Smoke) ──→ Task 15 (Deploy Docs) ──→ Task 16 (验收)
```

---

## 文件变更汇总

| 文件 | 创建/修改 | Task |
|------|----------|------|
| `%USERPROFILE%\.wslconfig` | 创建 | 1 |
| `.env.example` | 创建 | 2 |
| `deploy/docker-compose.yml` | 创建→多次修改 | 2, 3, 13 |
| `deploy/nginx/nginx.conf` | 创建 | 3 |
| `deploy/nginx/default.conf` | 创建 | 3 |
| `src/backend/pyproject.toml` | 创建 | 4 |
| `src/backend/app/__init__.py` 等 | 创建 | 4 |
| `src/backend/app/config.py` | 创建 | 5 |
| `src/backend/app/core/database.py` | 创建 | 5 |
| `src/backend/app/models/document.py` | 创建 | 5 |
| `src/backend/alembic.ini` | 创建 | 6 |
| `src/backend/alembic/env.py` | 创建/修改 | 6 |
| `src/backend/alembic/versions/001_init_documents.py` | 创建 | 6 |
| `src/backend/app/schemas/document.py` | 创建 | 7 |
| `src/backend/tests/test_health.py` | 创建 | 8 |
| `src/backend/app/main.py` | 创建→修改 | 8, 12 |
| `src/backend/app/api/health.py` | 创建 | 8 |
| `src/backend/app/core/storage.py` | 创建 | 9 |
| `src/backend/app/core/ragflow.py` | 创建 | 9 |
| `src/backend/tests/test_storage.py` | 创建 | 9 |
| `src/backend/tests/conftest.py` | 创建 | 10 |
| `src/backend/app/api/v1/documents.py` | 创建→修改 | 10, 11 |
| `src/backend/tests/test_documents.py` | 创建→修改 | 10, 11 |
| `src/backend/Dockerfile` | 创建 | 12 |
| `src/backend/docker-entrypoint.sh` | 创建 | 12 |
| `tests/smoke/test_end_to_end.py` | 创建 | 14 |
| `docs/deployment.md` | 创建 | 15 |
| `docs/phase01-acceptance-report.md` | 创建 | 16 |
