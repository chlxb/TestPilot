# 提案

## Why

目前引擎将项目、报告、登录态及 pytest 执行路径绑定在 `proj/` 内，独立部署时难以选择资产存放位置。将引擎代码与工作空间分离后，测试人员可以仅使用引擎及其虚拟环境，在任意可访问的磁盘目录维护和执行测试资产。

## What Changes

- 引擎新增独立 `.env` 配置及 `.env.example` 模板，统一管理工作空间和执行配置，按命令行参数、进程环境变量、引擎 `.env`、内置默认值的顺序取值。
- **BREAKING**：默认工作空间切换为以引擎根目录为基准的 `../workspace`，直接从空工作空间启用。`proj/projects`、`proj/reports`、`proj/.local` 等历史资产原地保留，实施期间不迁移、不删除，执行时不自动回退读取。
- `projects`、`reports`、`runs`、`.local` 可独立配置为绝对或相对路径，包括中文、空格及跨磁盘路径；提供工作空间初始化、路径查询和合法性检查。
- 验收、探索、回归统一使用解析后的路径，适配测试脚本、项目适配模块、公共 fixture、探索入口、报告及认证状态。原有报告目录命名、参数语义、退出码和证据归档约定继续适用。
- 更新三种 Agent 测试 Skill、引擎和根级开发文档，使用独立临时项目完成三种模式的端到端验证。
- 本次范围限于独立测试引擎、工作空间及其验证；需求管理、用例管理、资产版本管理、项目配置管理、前后端业务功能和数据库功能均不在范围内。

## Capabilities

### New Capabilities

- `engine-workspace`：引擎独立配置与路径解析、工作空间初始化和校验、外部项目执行、运行文件及登录态隔离、Agent 工作流接入。

### Modified Capabilities

- `platform-bootstrap`：明确平台初始化和前后端启动继续保持历史资产原状，独立引擎主动采用新工作空间且无历史资产回退。
- `test-report-directories`：报告基目录改为引擎配置的 reports 路径，保留分类、时间主题、冲突序号与本次运行产物集中保存规则。

## Impact

- `proj/testpilot/`、`proj/conftest.py`、`proj/checks/`、pytest 配置、引擎自身依赖及锁文件（新增依赖时）需要调整；外部项目脚本通过统一导入和 fixture 接口运行。
- `proj/.env.example`、相关忽略规则、`proj/README.md`、`proj/AGENTS.md`、三个 `proj/.agents/skills/testpilot-*/SKILL.md`、根 README、根 AGENTS 和 `workspace/README.md` 的路径说明需要同步。
- 根目录 `workspace` 默认承载新增测试资产，各路径也可独立指向其他目录。frontend、backend、数据库均无需安装、运行或修改。
- 历史 `proj/projects`、`proj/reports`、`proj/.local` 的文件布局及内容维持原状，验证使用临时目录和自建测试网页。
