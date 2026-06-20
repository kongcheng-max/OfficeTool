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
