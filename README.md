# OfficeTool — 企业级文档智能解析系统

> Enterprise Document Intelligence System — 基于 RAG + 知识图谱的私有化文档问答平台

[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12+-green.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-teal.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![Neo4j](https://img.shields.io/badge/Neo4j-5-4581c3.svg)](https://neo4j.com/)
[![Milvus](https://img.shields.io/badge/Milvus-2.4-4fc08d.svg)](https://milvus.io/)

---

## 📖 项目简介 | Project Overview

**OfficeTool** 是一套面向企业的**私有化文档智能解析与问答系统**。它利用大语言模型（LLM）、检索增强生成（RAG）和知识图谱技术，将海量非结构化文档（PDF、Word、Excel 等）转化为可检索、可问答的结构化知识资产，让企业员工能够通过自然语言快速获取文档中的答案。

**OfficeTool** is a privately-deployed enterprise document intelligence system. It leverages LLM, RAG, and Knowledge Graph technologies to transform massive unstructured documents (PDF, Word, Excel, etc.) into searchable, queryable structured knowledge assets — empowering employees to retrieve document answers through natural language.

### 核心能力 | Core Capabilities

- **📄 多格式解析 | Multi-format Parsing**：支持 PDF、DOCX、XLSX、PPTX、TXT、Markdown、CSV、JSON 等 20+ 格式
- **🧠 智能问答 | Intelligent Q&A**：基于 RAG 的自然语言问答，每个答案可追溯到原文
- **🕸️ 知识图谱 | Knowledge Graph**：自动抽取文档实体（人物、组织、日期、金额）并构建语义关联网络
- **🔍 混合检索 | Hybrid Retrieval**：向量检索 + BM25 关键词检索 + 图谱检索，RRF 融合排序
- **🏷️ 知识库管理 | Knowledge Base Management**：多知识库、标签、版本管理、批量上传
- **🔒 私有化部署 | Private Deployment**：全部组件运行在企业内网，数据不出域

---

## 🏗️ 技术架构 | Architecture

```
┌─────────────────────────────────────────────────────┐
│                    前端 Frontend                      │
│          React 18 + TypeScript + Tailwind CSS        │
│          Vite + React Router + Lucide Icons          │
└─────────────────────────────────────────────────────┘
                            │
┌─────────────────────────────────────────────────────┐
│                   后端 Backend                        │
│          FastAPI (Python 3.12) + SSE Streaming       │
│          SQLAlchemy Async + Alembic Migrations       │
└─────────────────────────────────────────────────────┘
                            │
┌─────────────────────────────────────────────────────┐
│                   数据层 Data Layer                    │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────┐  │
│  │PostgreSQL│ │  Milvus  │ │  Neo4j   │ │ MinIO  │  │
│  │ 关系数据 │ │ 向量检索  │ │ 知识图谱 │ │文档存储│  │
│  └──────────┘ └──────────┘ └──────────┘ └────────┘  │
└─────────────────────────────────────────────────────┘
                            │
┌─────────────────────────────────────────────────────┐
│                   模型层 Model Layer                   │
│     Ollama (Qwen2.5) + BGE-large-zh Embedding       │
└─────────────────────────────────────────────────────┘
```

### 技术栈 | Tech Stack

| 层级 | 技术选型 |
|------|----------|
| **后端框架** | FastAPI 0.115 (Python 3.12), Uvicorn |
| **前端框架** | React 18, TypeScript, Tailwind CSS, Vite |
| **关系数据库** | PostgreSQL 16 (SQLAlchemy Async + Alembic) |
| **向量数据库** | Milvus 2.4 (向量检索) |
| **图数据库** | Neo4j 5 (知识图谱) |
| **对象存储** | MinIO (S3 兼容文档存储) |
| **LLM** | Ollama — Qwen2.5（可替换为其他兼容模型） |
| **Embedding** | BAAI/bge-large-zh-v1.5 (1024 维) |
| **容器化** | Docker Compose (8 服务全量编排) |
| **反向代理** | Nginx |

---

## 🚀 快速开始 | Quick Start

### 前置条件 | Prerequisites

- **Docker** 20.10+ & Docker Compose v2
- **Ollama**（本地或远程，用于 LLM 推理）
- 推荐硬件：16 核 CPU, 64 GB RAM, 500 GB SSD

### 1. 克隆仓库 | Clone

```bash
git clone https://github.com/kongcheng-max/OfficeTool.git
cd OfficeTool
```

### 2. 配置环境变量 | Configure

```bash
cp .env.example .env
# 编辑 .env 文件，填写必要配置（数据库密码、Ollama 地址等）
```

### 3. 启动服务 | Start Services

```bash
# 启动核心服务（PostgreSQL + MinIO + Milvus + Neo4j + Nginx + Backend + Frontend）
docker compose -f deploy/docker-compose.yml up -d

# 如需 RAGFlow 高级文档解析（可选）：
docker compose -f deploy/docker-compose.yml --profile ragflow up -d
```

### 4. 初始化数据库 | Initialize Database

```bash
docker compose -f deploy/docker-compose.yml exec backend alembic upgrade head
```

### 5. 访问系统 | Access

| 服务 | 地址 |
|------|------|
| **Web 前端** | http://localhost:3000 |
| **API 文档 (Swagger)** | http://localhost:8000/docs |
| **MinIO 控制台** | http://localhost:9001 |

### 6. 拉取模型 | Pull Models

```bash
# 在 Ollama 主机上拉取所需模型
ollama pull qwen2.5:latest
# Embedding 模型由 FlagEmbedding 自动下载到本地
```

---

## 📂 项目结构 | Project Structure

```
OfficeTool/
├── deploy/                     # Docker Compose 部署配置
│   ├── docker-compose.yml      # 全量服务编排（8 个服务）
│   └── nginx/                  # Nginx 反向代理配置
├── src/
│   ├── backend/                # FastAPI 后端
│   │   ├── app/
│   │   │   ├── api/v1/         # REST API 路由
│   │   │   │   ├── chat.py         # SSE 流式问答
│   │   │   │   ├── knowledge_bases.py  # 知识库 CRUD
│   │   │   │   ├── documents.py     # 文档管理
│   │   │   │   ├── graph.py        # 知识图谱 API
│   │   │   │   ├── tags.py         # 标签管理
│   │   │   │   ├── versions.py     # 版本管理
│   │   │   │   ├── dashboard.py    # 仪表盘统计
│   │   │   │   ├── batch.py        # 批量上传
│   │   │   │   └── feedback.py     # 问答反馈
│   │   │   ├── core/           # 核心组件
│   │   │   │   ├── database.py     # 数据库连接
│   │   │   │   ├── milvus.py       # Milvus 客户端
│   │   │   │   ├── neo4j.py        # Neo4j 客户端
│   │   │   │   ├── storage.py      # MinIO 对象存储
│   │   │   │   ├── ollama.py       # Ollama LLM 客户端
│   │   │   │   └── dependencies.py # FastAPI 依赖注入
│   │   │   ├── models/         # SQLAlchemy 数据模型
│   │   │   ├── schemas/        # Pydantic 请求/响应模型
│   │   │   ├── rag/            # RAG 管道
│   │   │   │   ├── chunker.py      # 文档智能分块
│   │   │   │   ├── embedder.py     # 向量化 (BGE)
│   │   │   │   ├── retriever.py    # 混合检索 + RRF 融合
│   │   │   │   ├── generator.py    # LLM 答案生成
│   │   │   │   ├── entity_extractor.py  # 实体抽取
│   │   │   │   ├── graph_writer.py     # 图谱写入
│   │   │   │   └── graph_retriever.py  # 图谱检索
│   │   │   ├── services/       # 业务服务层
│   │   │   │   ├── ingestion.py     # 文档入库管道
│   │   │   │   ├── batch_service.py # 批量上传服务
│   │   │   │   └── query_rewriter.py # 查询改写
│   │   │   ├── config.py       # 全局配置 (Pydantic Settings)
│   │   │   └── main.py         # FastAPI 应用入口
│   │   ├── tests/              # 后端测试（pytest）
│   │   └── alembic/            # 数据库迁移
│   └── frontend/               # React 前端
│       └── src/
│           ├── pages/          # 页面组件
│           │   ├── ChatPage.tsx            # 智能问答
│           │   ├── KnowledgeBasePage.tsx   # 知识库管理
│           │   ├── DocumentListPage.tsx    # 文档列表
│           │   ├── UploadPage.tsx          # 文档上传
│           │   ├── DocumentGraphPage.tsx   # 文档知识图谱
│           │   ├── DashboardPage.tsx       # 仪表盘
│           │   └── BatchUploadPage.tsx     # 批量上传
│           ├── components/     # 通用组件
│           ├── hooks/          # 自定义 Hooks
│           ├── types/          # TypeScript 类型定义
│           └── lib/            # API 客户端 & 工具函数
├── specs/                      # 需求规格说明书
├── docs/                       # 设计文档 & 实施计划
└── .claude/                    # Claude Code 配置
```

---

## 🔧 开发指南 | Development

### 后端开发 | Backend

```bash
cd src/backend
python -m venv .venv
source .venv/Scripts/activate  # Windows
# source .venv/bin/activate    # Linux/Mac
pip install -r requirements.txt
cp .env.example .env
# 编辑 .env, 将服务地址改为 localhost（非 Docker 环境）
uvicorn app.main:app --reload --port 8000
```

运行测试 | Run Tests：
```bash
cd src/backend
pytest tests/ -v  # 122+ tests
```

### 前端开发 | Frontend

```bash
cd src/frontend
npm install
npm run dev  # Vite dev server → http://localhost:5173
```

类型检查 | Type Check：
```bash
npx tsc --noEmit
```

---

## 📊 项目阶段 | Project Phases

| 阶段 | 名称 | 状态 |
|------|------|------|
| **Phase 01** | 基础搭建 — 项目骨架、数据库、MinIO、Milvus | ✅ 完成 |
| **Phase 02** | 模型调优与试点 — Ollama 集成、RAG 管线、部署 | ✅ 完成 |
| **Phase 03** | 功能完善与推广 — 知识图谱、仪表盘、批量上传、标签/版本 | ✅ 完成 |
| **Phase 04** | 全面上线与运维 — 监控、告警、性能优化 | 📅 计划中 |

---

## 🌟 核心特性详解 | Feature Highlights

### 混合检索 + RRF 融合 | Hybrid Retrieval + RRF Fusion

系统同时使用三种检索路径，并通过 RRF（Reciprocal Rank Fusion）算法融合排序：

- **向量检索（Vector）**：基于 BGE-large-zh 的语义相似度检索（权重 0.7）
- **关键词检索（BM25）**：基于 PostgreSQL 全文检索的精确匹配（权重 0.3）
- **图谱检索（Graph）**：基于 Neo4j 的实体关联扩展检索（权重 0.15）

### 知识图谱 | Knowledge Graph

- **实体抽取**：自动识别文档中的人物、组织、日期、金额、文档 ID
- **关系构建**：基于共现分析构建实体间语义关联
- **图谱可视化**：前端 D3.js 力导向图展示文档知识网络

### 查询改写 | Query Rewriting

- 将用户口语化问题改写为更精确的检索查询
- 生成多个备选查询提升召回率
- SSE 流式推送 `rewritten` 事件，前端可展示改写结果

### 流式问答 | Streaming Q&A

- 基于 SSE（Server-Sent Events）的流式响应
- 事件类型：`rewritten` → `references` → `chunk` → `done`
- 支持多轮对话（conversation_id 复用）

---

## 🤝 贡献指南 | Contributing

欢迎提交 Issue 和 Pull Request！请遵循以下规范：

1. Fork 本仓库
2. 创建特性分支：`git checkout -b feature/amazing-feature`
3. 提交代码：`git commit -m 'feat: add amazing feature'`
4. 推送到分支：`git push origin feature/amazing-feature`
5. 提交 Pull Request

### 提交规范 | Commit Convention

本项目使用 [Conventional Commits](https://www.conventionalcommits.org/)：

- `feat:` — 新功能
- `fix:` — 修复 Bug
- `docs:` — 文档更新
- `test:` — 测试相关
- `refactor:` — 代码重构
- `chore:` — 构建/工具变更

---

## 📄 License

MIT License — 详见 [LICENSE](LICENSE) 文件。

---

## 🙏 致谢 | Acknowledgments

- [FastAPI](https://fastapi.tiangolo.com/) — 现代化的 Python Web 框架
- [Milvus](https://milvus.io/) — 开源向量数据库
- [Neo4j](https://neo4j.com/) — 图数据库平台
- [Ollama](https://ollama.com/) — 本地 LLM 运行平台
- [BGE](https://huggingface.co/BAAI/bge-large-zh-v1.5) — 中文 Embedding 模型
- [Qwen](https://github.com/QwenLM/Qwen) — 通义千问大语言模型
