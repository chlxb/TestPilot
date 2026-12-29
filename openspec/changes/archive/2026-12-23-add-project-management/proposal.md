# 项目管理变更提案

## Why

TestPilot 已支持独立引擎和外部工作空间，但 Web 平台仍缺少项目级业务记录和项目创建入口，后续需求、用例、测试任务及报告难以建立统一关联。通过前端创建正式项目并同步初始化其资产目录，可从首个业务模块开始建立稳定、可持久化的项目身份和资产归属。

## What Changes

- 在前端新增「项目管理」导航、工作台入口及业务页面，支持项目列表、搜索、创建、详情查看、编辑和全局项目选择，刷新页面后恢复有效的已选项目。
- 建立正式项目数据模型，包含系统生成的稳定项目 ID、可编辑项目名称、唯一且稳定的项目标识、可选描述和创建、更新时间。项目名称允许重复，项目标识遵循现有引擎项目命名规则。
- 后端通过 SQLite 持久化项目元数据和相对资产路径索引，向前端提供统一 HTTP API；后续需求、用例、测试任务、报告及测试配置均可使用项目 ID 关联。
- 前端创建项目时，后端使用独立引擎 CLI 查询有效工作空间并执行项目目录初始化，建立 `requirements/`、`cases/`、`tests/`、`pages/` 等共享资产目录，避免直接操作未验证的默认路径。处理重复创建、目录冲突、部分失败和重试，保护已有文件。
- 项目是共享测试资产的基本归属，测试配置将在后续变更中独立关联项目，以支持同一组需求、用例和脚本在不同 URL、账户、数据条件下使用。
- 本次范围为项目基础管理及创建闭环，测试配置管理、需求及用例内容管理、执行任务、报告管理、历史资产迁移、项目删除和 Agent 测试集成另行规划。

## Capabilities

### New Capabilities

- `project-management`：平台项目数据模型、持久化、创建及查询编辑接口、项目管理页面、全局项目选择和创建一致性。

### Modified Capabilities

- `frontend-navigation`：增加项目管理的独立导航与工作台入口。
- `engine-workspace`：增加基于有效工作空间、可由平台调用的项目目录初始化命令与冲突、重试协议。

## Impact

- `frontend/src/router/`、`frontend/src/views/`、`frontend/src/api/`、`frontend/src/stores/`、`frontend/src/layouts/` 及相关导航、显示和项目操作验证；沿用 Vue、Element Plus、Pinia 和 HTTP 客户端。
- `backend/app/` 新增项目 API、请求响应模型、业务服务、SQLite 数据访问及引擎 CLI 适配器。使用 `DATABASE_PATH`（默认 `../data/testpilot.db`）保存项目记录，通过 `ENGINE_ROOT` 定位引擎独立虚拟环境。
- `proj/testpilot/` 新增项目目录初始化能力，复用现有配置和 `Workspace` 路径管理；引擎独立运行、现有三种测试模式和报告命名规则继续适用。
- 更新根及相关模块 README、开发约定和 `data/README.md`、`workspace/README.md`，说明项目创建入口、项目与共享资产的数据关系及联调方式。
- 在独立临时数据库和工作空间验证完整创建流程及异常场景，包括 IFEC 项目示例；历史 `proj/projects/ifec` 等资产原地保留。
