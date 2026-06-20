# Phase 02 部署指南

## 前置条件

1. Docker Desktop 已安装并运行
2. Ollama for Windows 已安装
3. Qwen2.5 模型已拉取: `ollama pull qwen2.5:latest`

## 快速启动

### 1. 安装 Ollama + 拉取模型

```powershell
# 在 Windows 宿主机上
winget install Ollama.Ollama
ollama serve  # 启动服务 (默认 :11434)
ollama pull qwen2.5:latest  # 拉取 Q4_K_M 量化版 (~4.6GB)
```

### 2. 启动 Docker 服务

```bash
cd deploy
docker compose up -d          # 核心服务
docker compose --profile ragflow up -d  # + 解析引擎
```

### 3. 初始化数据库

```bash
docker compose exec fastapi alembic upgrade head
```

### 4. 启动前端 (开发模式)

```bash
cd src/frontend
npm install
npm run dev  # http://localhost:5173
```

## 端口映射

| 服务 | 端口 | 说明 |
|------|------|------|
| Ollama | 11434 | Windows 宿主机 |
| Nginx | 80 | 反向代理 + 前端 |
| Frontend Dev | 5173 | Vite dev server |
| FastAPI | 8000 | API |
| PostgreSQL | 5432 | 数据库 |
| Milvus | 19530 | 向量库 |
