# Proposal

## Why

TestPilot 目前只有可独立执行的 Agent 测试引擎。要让一名测试人员在单机上通过浏览器使用平台，首先需要让前端、后端能独立启动、切换环境，并在开发时连通，同时保留引擎原有的使用方式。

## What Changes

- 在根目录并列组织 `frontend/`、`backend/`、`proj/`。前端采用 Vue 3、Vite、TypeScript 和 Element Plus，后端采用 FastAPI 和独立的 uv 环境。
- 前后端分别维护 `.env`、`.env.development`、`.env.production`。明确本地覆盖、参数校验、配置生效时间和可公开字段，不引入运行时 JSON 配置或热更新服务。
- 用空白应用首页和健康检查验证独立启动及开发代理连通性。根目录 README 与分层 AGENTS.md 记录开发、验证、依赖边界和数据归属。
- 规划根级 `workspace/`、`data/`、`logs/` 和 `scripts/`，区分未来平台数据与引擎当前实际路径。根目录统一维护 OpenSpec。

## Capabilities

### New Capabilities

- `platform-bootstrap`: 约定前端、后端及独立引擎的启动边界、分环境配置和基础连通性。

### Modified Capabilities

## Impact

实施时新增前后端骨架、依赖锁文件、非敏感配置、验证用例和开发说明。现有 `proj` 的依赖、命令、资产、报告及 `test-report-directories` 规范保持不变。

本变更不实现测试业务页面或接口、调度、AI 接入、数据库业务表、引擎调用协议、安装程序或资产迁移。
