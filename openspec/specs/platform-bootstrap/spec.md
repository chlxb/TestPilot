# platform-bootstrap Specification

## Purpose

让开发和部署人员能够在同一台电脑上分别启动 TestPilot 前端、后端和已有测试引擎，按模块选择开发或生产环境，验证基本连通性，并确保初始化平台时已有测试资料保持原样。

## Requirements

### Requirement: 三个子项目独立运行
平台必须（SHALL）支持在平级的 `frontend/`、`backend/`、`proj/` 内分别安装依赖并使用各自的启动入口。任一模块的基础启动不得依赖另两个模块的进程。

#### Scenario: 单独启动前端
- **WHEN** 后端和引擎均未启动，开发人员在 frontend 执行 `npm run dev`
- **THEN** 首页可以打开并显示配置的应用标题

#### Scenario: 单独启动后端
- **WHEN** 未构建前端且未安装引擎依赖，在 backend 启动服务
- **THEN** 服务可响应健康检查，启动过程不触发测试引擎

#### Scenario: 保持引擎入口
- **WHEN** 前后端均未启动，在 proj 使用原有虚拟环境执行 `python -m testpilot --help`
- **THEN** 仍可查看 acceptance、explore 和 regression 三种模式及原有选项

### Requirement: 环境文件隔离与优先级
前后端必须（SHALL）只从各自模块目录读取环境文件。相同键从高到低依次采用进程环境变量、`.env.<模式>.local`、`.env.<模式>`、`.env.local`、`.env` 和内置默认值。共享文件只含非敏感配置。

#### Scenario: 多层覆盖
- **WHEN** 同一参数在多个来源设置不同值，并逐层移除最高优先级的值后重新启动或构建
- **THEN** 两个模块各自按规定顺序取值，另一模式专属配置不参与覆盖

#### Scenario: 仅后端持有的配置
- **WHEN** 后端本地文件含仅用于验证的专属标记，前端执行生产构建
- **THEN** 前端产物中没有该标记，访问首页不请求运行时配置 JSON

### Requirement: 前端按模式加载配置
前端必须（SHALL）在开发启动时使用 development，在生产构建时使用 production。标题、API 基地址和请求超时时间由选定环境决定。

#### Scenario: 开发与生产值不同
- **WHEN** 为两个环境配置不同标题，分别执行 `npm run dev` 和 `npm run build` 并预览构建产物
- **THEN** 开发页面显示开发标题，生产页面显示生产标题，修改生产环境文件后需重新构建才影响已有产物

#### Scenario: 前端参数错误
- **WHEN** 请求超时时间配置为负数或非数字
- **THEN** 开发启动或生产构建失败并提示配置键名

### Requirement: 后端按启动环境校验配置
后端必须（SHALL）从进程环境变量 APP_ENV 选择 development 或 production，未设置时使用 development。环境、监听端口或必填参数无效时必须在监听前拒绝启动，并提示错误字段。

#### Scenario: 生产环境启动
- **WHEN** 设定 APP_ENV 为 production 并使用随项目提供的默认配置启动
- **THEN** 服务默认仅监听本机，关闭调试与自动重载，重启后采用更新的生产配置

#### Scenario: 无效配置
- **WHEN** APP_ENV 为未知值或 SERVER_PORT 超出 1 到 65535
- **THEN** 服务以非零状态退出，提示对应字段且不打印整份配置

#### Scenario: 路径稳定
- **WHEN** 从不同工作目录用同一后端配置启动
- **THEN** 相对路径均以 backend 目录为基准，解析到相同的工作空间、数据和日志位置

### Requirement: 基础连通性
平台必须（SHALL）提供无业务副作用的健康检查。默认配置下，直接访问后端与通过前端开发代理访问的结果一致。

#### Scenario: 开发代理转发
- **WHEN** 两个服务均以开发默认值启动，分别向两个服务发送 `GET /api/health`
- **THEN** 两者均返回 HTTP 200 和 `{"status":"ok"}`，不暴露路径、凭据或环境变量

### Requirement: 初始化保留原有测试资产
平台初始化与前后端基础启动必须（SHALL）保留 `proj/projects/`、`proj/reports/` 和 `proj/.local/` 原有位置及内容，不自动导入、复制测试资产或触发引擎工作空间初始化。独立引擎按其自身配置使用新工作空间，历史资产原地保留且不得自动迁移或回退读取。

#### Scenario: 已有项目首次启动平台
- **WHEN** 已存在需求、用例、脚本和历史报告，完成平台初始化、前端构建及后端健康检查
- **THEN** 原文件清单和内容不变，工作空间没有因此产生引擎资产副本或新增测试报告

#### Scenario: 独立引擎切换工作空间
- **WHEN** 前后端未启动且引擎首次初始化默认工作空间
- **THEN** 引擎创建外部资产目录，历史 `proj/` 测试资料保持原位和原内容，前后端不参与初始化
