# Design

## Context

根目录目前包含统一的 `openspec/` 和引擎 `proj/`。引擎通过自己的 uv 环境运行 Python 3.12，入口切换到引擎根目录，使用 `projects/`、`reports/` 和 `.local/`。现有报告测试覆盖输出路径和用例选择。直接修改这些路径会牵涉项目适配、公共夹具和历史资料，因此保持现状。

## Goals / Non-Goals

以单机、单人、单项目为起点，交付可分别启动的最小骨架。开发人员能通过环境文件调整配置，并按 README 验证两个服务连通、引擎独立。

本期范围止于首页标题、服务健康检查、基础配置、目录和开发规范。暂不实现任务、资产、报告管理、模型接入、登录、数据库初始化、生产托管和部署脚本。用例文件格式与引擎协议留待对应变更确定。

## Decisions

### 1. 模块与依赖边界

| 目录 | 本期职责 | 开发约定 |
| --- | --- | --- |
| frontend | Vue 3、Vite、TypeScript、Element Plus，npm 锁定依赖 | 页面归 src/views，组件归 components，请求封装和响应适配归 api，配置归 config，类型归 types，映射归 enums 或 constants，通用逻辑归 utils 或 composables |
| backend | Python 3.12、FastAPI、Uvicorn、Pydantic Settings，维护独立 pyproject.toml、uv.lock 和 .venv | app/api 处理 HTTP，core 管配置，schemas 管输入输出，services 管业务，repositories 管持久化，adapters/engine 隔离引擎协议 |
| proj | 保持已有 CLI、Skill、测试和锁文件 | 沿用 proj/AGENTS.md，保留公共夹具和项目级适配边界 |

仅为实际使用的模块建立代码文件。后续按需接入 Vue Router、Pinia、Axios、SQLite、SQLAlchemy 和 Alembic。前端仅经后端 API 访问平台。未来后端通过独立进程和明确的输入输出协议调用引擎，避免直接导入引擎或共用 Python 环境导致依赖冲突。本期不启动子进程。

根级 AGENTS.md 记录跨模块规则，局部实现遵循最近的 AGENTS.md。全项目使用根级 OpenSpec，跨模块变更按模块分组任务并包含联调验证。

### 2. 每个模块拥有自己的配置

两个模块分别提交非敏感的 `.env`、`.env.development`、`.env.production`，忽略 `.env.local` 和 `.env.*.local`。按公共、公共本地、模式、模式本地的顺序加载，进程变量优先。后端先从进程读取并校验 APP_ENV，再拼接文件名，避免从待选择的文件反向指定模式。前端以 Vite mode 为准，避免再维护一套模式选择变量。

| 范围 | 建议默认值 | 生效方式 |
| --- | --- | --- |
| 前端公共 | VITE_APP_TITLE=TestPilot，VITE_API_BASE_URL=/api，VITE_API_TIMEOUT=30000 毫秒 | 重启开发服务或重新构建 |
| 前端开发 | VITE_DEV_PORT=5173，VITE_PROXY_TARGET=http://127.0.0.1:8800 | 仅开发代理使用 |
| 前端生产 | VITE_API_BASE_URL=/api | 同源相对路径，生产路由由部署层负责 |
| 后端公共 | SERVER_HOST=127.0.0.1，SERVER_PORT=8800，API_PREFIX=/api | 重启后端 |
| 后端开发 / 生产 | APP_DEBUG、SERVER_RELOAD 分别为 true / false，LOG_LEVEL 分别为 DEBUG / INFO | 重启后端 |
| 后端预留路径 | WORKSPACE_ROOT=../workspace，DATABASE_PATH=../data/testpilot.db，LOG_DIR=../logs/backend，ENGINE_ROOT=../proj | 相对 backend 根解析，启动仅解析路径 |

前端在 Vite 配置阶段加载并验证模式参数，应用通过 src/config 的类型化接口读取公开值。检查非空标题、API 路径、正整数超时和开发端口。生产构建不依赖开发代理参数。后端在 app/core/config.py 校验模式、端口、布尔值、路径和日志级别。错误仅指出字段和约束。各自加载可防止构建过程误读后端配置。按环境重新构建或重启符合现有交付方式，省去浏览器额外拉取配置和配置热更新逻辑。

### 3. 最小联通验证

开发时浏览器访问前端同源路径，Vite 将 /api 原样转发至后端。后端注册 API_PREFIX 下的 /health，仅返回服务存活状态。首页无需等待健康检查才能渲染。通过直接请求和代理请求对比响应，避免为联调引入测试业务、数据库依赖或宽泛跨域规则。

### 4. 数据归属

根目录用说明文件标记预留目录。未来 workspace/projects 保存需求、用例、脚本和项目适配，workspace/reports 保存按类型分组的报告，workspace/runs 保存执行记录文件与快照，workspace/.local 保存本地认证状态。data 用于 SQLite 元数据、关联和查询索引，logs 保存平台日志，scripts 预留维护工具。文件正文以工作空间为准，索引使用相对路径。当前不初始化数据库、不创建项目副本、不扫描导入历史报告。

## Risks / Trade-offs

- 本地覆盖文件影响生产构建 → 使用干净环境验证生产构建，文档明确模式文件与本地文件优先级。前端变量一律视为可公开信息。
- 修改后端端口后代理失联 → README 标明 SERVER_PORT 与 VITE_PROXY_TARGET 的配套修改及直连排查步骤。
- 根级忽略规则误伤可提交配置或已有引擎文件 → 限定目录范围，保留 proj/.gitignore，检查模板可跟踪、本地覆盖和运行数据被忽略。

## Migration Plan

实施前记录引擎资产清单和内容摘要。先建立根目录约定，再分别初始化前后端，最后进行两种环境的验证并比对原资产。回退仅撤回本变更新增的骨架和文档改动，保留所有本地配置、用户数据及原引擎。
