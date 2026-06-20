# Agents.md — 文档智能解析系统

> 本项目采用 **Agents + Skills** 驱动开发模式。每个 AI 开发角色（Agent）在对应阶段接棒推进，通过 Superpowers Skills 编排工作流，确保从需求到交付的全程可追溯、可审查。

---

## 一、开发哲学

### 1.1 核心理念

- **角色分工，各司其职**：Architect 定方向，Backend/Frontend 做实现，DevOps 保部署，QA 守质量
- **Skills 编排，流程固化**：每个阶段固定走 `brainstorming → writing-plans → executing-plans → code-review → verification` 流水线
- **渐进交付，逐阶段验收**：四个 Phase 顺序推进，前一 Phase 验收通过才进入下一 Phase
- **文档先行，代码后写**：任何功能实现前必须先有 Spec，任何 Spec 必须经过 brainstorming 澄清

### 1.2 Skills 驱动流水线

```
┌──────────────────────────────────────────────────────────────────────┐
│                      Phase N 开发流水线                               │
│                                                                      │
│  brainstorming ──→ writing-plans ──→ executing-plans ──→ code-review │
│       │                                    │                  │      │
│   (Architect)                    (Backend + Frontend)    (同角色交叉)  │
│                                                                      │
│                                              ↓                       │
│                              verification-before-completion ←────────┘
│                                      │                               │
│                                  (QA Agent)                          │
└──────────────────────────────────────────────────────────────────────┘
```

---

## 二、AI 开发角色定义

### 2.1 Architect（架构师）

| 项目 | 内容 |
|------|------|
| **职责** | 系统架构决策、技术选型验证、组件边界拆解、Spec 编写 |
| **核心 Skills** | `brainstorming`, `writing-plans` |
| **辅助 Skills** | `deep-research`（技术调研）, `dispatching-parallel-agents`（复杂调研并行） |
| **工作时机** | 每个 Phase 启动时先行介入 |
| **产出物** | Phase Spec 文件、技术决策记录、组件拆解方案 |

**工作规范**：
- 每个 Phase 开始前，先通过 `brainstorming` 澄清该 Phase 的目标、范围和约束
- 调研结果写入 Spec 的技术方案章节
- 产出的 Spec 必须经过用户确认后才能移交给 Backend/Frontend Agent
- 技术选型遵循需求文档第五章的建议方案，优先复用已有组件

### 2.2 Backend Dev（后端开发）

| 项目 | 内容 |
|------|------|
| **职责** | 解析引擎集成、RAG 管线开发、API 接口实现、数据库设计、LLM 对接 |
| **核心 Skills** | `executing-plans`, `test-driven-development`, `code-review` |
| **辅助 Skills** | `systematic-debugging`（问题排查）, `subagent-driven-development`（多模块并行） |
| **工作时机** | 每个 Phase 的 Plan 确认后进入实现阶段 |
| **产出物** | 后端代码、API 文档、单元测试、集成测试 |

**工作规范**：
- 严格遵循 `test-driven-development`：先写测试，再写实现
- 复杂模块使用 `subagent-driven-development` 拆分为独立子任务并行推进
- 每个模块完成后先自检（`code-review`），再提交给 QA Agent
- API 接口需同时提供 OpenAPI 3.0 规范文档

### 2.3 Frontend Dev（前端开发）

| 项目 | 内容 |
|------|------|
| **职责** | Web UI 开发、交互设计、拖拽上传、知识库管理界面、问答界面 |
| **核心 Skills** | `frontend-design`, `executing-plans`, `code-review` |
| **辅助 Skills** | `subagent-driven-development`（页面并行开发）, `systematic-debugging` |
| **工作时机** | 与 Backend Dev 并行推进（Phase 02 起） |
| **产出物** | 前端代码、组件库、交互原型、E2E 测试 |

**工作规范**：
- 先通过 `frontend-design` 产出视觉方案，经用户确认后再编码
- 组件开发遵循原子设计原则（Atoms → Molecules → Organisms → Pages）
- API 对接使用 MSW（Mock Service Worker）模拟后端，前后端解耦并行

### 2.4 DevOps（运维部署）

| 项目 | 内容 |
|------|------|
| **职责** | 环境搭建、Docker 编排、CI/CD 管线、安全加固、监控配置 |
| **核心 Skills** | `executing-plans`, `verification-before-completion` |
| **辅助 Skills** | `security-review`（安全审计） |
| **工作时机** | Phase 01 全阶段 + 每个 Phase 的部署验证环节 |
| **产出物** | Docker Compose 文件、部署文档、监控配置、安全报告 |

**工作规范**：
- 所有服务必须容器化部署
- 部署配置纳入版本管理
- 每次部署后执行冒烟测试（`verification-before-completion`）

### 2.5 QA（质量保障）

| 项目 | 内容 |
|------|------|
| **职责** | 测试策略制定、验收测试执行、准确率验证、性能基准测试 |
| **核心 Skills** | `systematic-debugging`, `verification-before-completion` |
| **辅助 Skills** | `code-review`（测试代码质量审查） |
| **工作时机** | 每个 Phase 收尾阶段 + 关键模块交付时 |
| **产出物** | 测试报告、Bug 清单、性能基准报告、验收报告 |

**工作规范**：
- 对照 Phase Spec 中的验收标准逐项核验
- 发现 Bug 提交 `systematic-debugging` 流程，定位根因后指派对应 Agent 修复
- 每个 Phase 的验收报告需包含：功能完整性、准确率、性能指标、已知问题

---

## 三、Skills 清单与使用场景

### 3.1 Superpowers Skills

| Skill | 使用场景 | 调用 Agent |
|-------|---------|-----------|
| `brainstorming` | Phase 启动时澄清需求、方案选型 | Architect |
| `writing-plans` | 将 Spec 拆解为可执行的实现计划 | Architect |
| `executing-plans` | 按计划逐步实现功能模块 | Backend / Frontend / DevOps |
| `test-driven-development` | 后端模块开发（先测试后实现） | Backend |
| `subagent-driven-development` | 多模块并行开发时独立子任务调度 | Backend / Frontend |
| `code-review` | 代码审查（自检 + 交叉审查） | Backend / Frontend |
| `frontend-design` | 前端视觉方案设计与组件规划 | Frontend |
| `systematic-debugging` | Bug 排查、性能问题诊断 | QA / All |
| `verification-before-completion` | Phase 收尾验收、功能核验 | QA / DevOps |
| `security-review` | 安全漏洞扫描与修复建议 | DevOps |
| `deep-research` | 技术选型调研、竞品分析 | Architect |
| `dispatching-parallel-agents` | 大规模文件探索、多维度调研 | Architect |

### 3.2 其他可用 Skills

| Skill | 使用场景 |
|-------|---------|
| `code-review`（独立） | PR 审查、代码质量把控 |
| `simplify` | 代码重构与简化 |
| `verify` | 运行时验证功能正确性 |
| `init` | 初始化项目 CLAUDE.md |

---

## 四、Phase → Agent 映射矩阵

```
                    Phase 01    Phase 02    Phase 03    Phase 04
                   基础搭建    模型调优    功能完善    全面上线
                   ────────   ────────   ────────   ────────
Architect           ★ 主导      ★ 主导      ★ 主导      ★ 主导
Backend Dev         △ 配合      ★ 主导      ★ 主导      △ 配合
Frontend Dev         —         ★ 主导      ★ 主导      △ 配合
DevOps              ★ 主导      △ 配合      △ 配合      ★ 主导
QA                  △ 验收      ★ 验收      ★ 验收      ★ 验收

★ 主导执行   △ 协作配合   — 不参与
```

---

## 五、开发流程与通信协议

### 5.1 Phase 启动流程

```
1. Architect 读取「需求文档.md」+ 上一 Phase Spec
2. Architect 调用 brainstorming → 澄清本 Phase 目标与方案
3. Architect 调用 writing-plans → 产出 Phase Spec 到 specs/
4. Architect 将 Spec 提交用户确认
5. 用户确认后，Architect 将任务拆解并指派给对应 Agent(s)
```

### 5.2 并行开发流程（Phase 02 起）

```
         ┌──→ Backend Dev (TDD) ──→ Backend 自检 ──┐
Spec ────┤                                          ├──→ QA 集成验收
         └──→ Frontend Dev (Design) ──→ FE 自检 ───┘
                          │
                    DevOps (持续集成)
```

### 5.3 验收流程

```
1. QA 读取 Phase Spec 验收标准
2. QA 调用 verification-before-completion → 逐项核验
3. 未通过项 → QA 调用 systematic-debugging → 定位根因 → 指派对应 Agent
4. Agent 修复 → QA 复验
5. 全部通过 → QA 出具验收报告 → Phase 收尾
```

### 5.4 通信约定

| 场景 | 方式 |
|------|------|
| Agent 间任务移交 | 通过 Spec 文件中的「Agent 指派」字段 + Todo 工具传递 |
| 技术决策争议 | 升级到 Architect 决策，记录到技术决策日志 |
| 阻塞问题上报 | 立即在 Todo 中标记为 blocked，附带阻塞原因 |
| 跨 Phase 知识传递 | 写入 `specs/` 目录下的 Phase Spec 文件，后续 Agent 读取 |

---

## 六、代码仓库约定

### 6.1 分支策略

```
main
  └── phase-01/基础搭建
  └── phase-02/模型调优
  └── phase-03/功能完善
  └── phase-04/全面上线
```

### 6.2 目录结构规划

```
d:\Claude\OfficeTool\
├── agents.md                  # 本文件
├── 需求文档.md                 # 业务需求
├── specs/                     # 各阶段规格文件
│   ├── phase-01-基础搭建.md
│   ├── phase-02-模型调优与试点.md
│   ├── phase-03-功能完善与推广.md
│   └── phase-04-全面上线与运维.md
├── src/                       # 源代码
│   ├── backend/               # 后端服务
│   ├── frontend/              # 前端应用
│   └── shared/                # 共享类型定义
├── deploy/                    # 部署配置
│   ├── docker-compose.yml
│   └── nginx/
├── tests/                     # 测试用例
│   ├── unit/
│   ├── integration/
│   └── e2e/
├── docs/                      # 技术文档
│   ├── api/
│   └── architecture/
└── scripts/                   # 工具脚本
```

### 6.3 代码规范

- 后端优先使用 Python（FastAPI）+ 需求文档推荐组件
- 前端优先使用 React + TypeScript
- 所有 API 必须有 OpenAPI 文档
- 配置与代码分离（环境变量 / .env 文件）
- 敏感信息不入库（.env 进 .gitignore）

---

## 七、质量门禁

| 门禁 | 阶段 | 要求 |
|------|------|------|
| Spec 确认 | Plan 后 | 用户确认 Phase Spec |
| 代码审查 | Implement 后 | `code-review` 通过，无高危/严重问题 |
| 测试覆盖 | Implement 后 | 单元测试覆盖率 ≥ 80% |
| E2E 测试 | QA 验收 | 核心流程 E2E 通过 |
| 安全审计 | QA 验收 | `security-review` 无严重漏洞 |
| 性能基准 | QA 验收 | 满足 Phase Spec 中性能指标 |
| 验收报告 | Phase 收尾 | QA 出具验收报告，全部通过 |

---

## 八、Agent 上下文恢复指南

当 Agent 在新会话中被激活时，按以下顺序恢复上下文：

1. 读取本文件 `agents.md`，确认自身角色和职责
2. 读取 `需求文档.md`，了解项目全貌
3. 读取当前 Phase 对应的 `specs/phase-0X-*.md`，了解当前阶段目标
4. 读取上一 Phase 的 Spec，了解已完成工作和遗留问题
5. 读取 `specs/` 中可能的返工/变更记录
