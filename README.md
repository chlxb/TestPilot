# TestPilot

单机 Web 测试平台的基础工程。三个模块独立安装、独立启动，根目录统一维护 OpenSpec。

| 模块 | 入口 | 责任 |
| --- | --- | --- |
| [frontend](frontend/README.md) | npm run dev | Vue 3 页面与开发代理 |
| [backend](backend/README.md) | uv run python -m app.main | FastAPI 服务和环境配置 |
| [proj](proj/README.md) | .venv/Scripts/python.exe -m testpilot --help | 独立 Agent 测试引擎 |

## 本机联调

准备 Node.js 22.13+、npm、uv 和 Python 3.12。在根目录打开两个 PowerShell 终端。首次使用项目管理或更新引擎依赖后，先同步引擎的独立环境。健康检查只验证后端服务，创建项目时才会调用引擎。

```powershell
# 终端一
uv sync --project proj --locked --cache-dir proj/.uv-cache
Set-Location backend
uv sync --locked
$env:APP_ENV = 'development'
uv run python -m app.main
```

```powershell
# 终端二
Set-Location frontend
npm ci
npm run dev
```

访问 http://127.0.0.1:5173 进入工作台。顶栏显示管理后端连接状态，后端关闭时导航仍可使用，恢复服务后点击重试。在另一终端执行以下请求，两次均应得到 status 为 ok 的响应。

```powershell
Invoke-RestMethod http://127.0.0.1:8800/api/health
Invoke-RestMethod http://127.0.0.1:5173/api/health
```

如代理请求失败，先检查后端直连。修改 backend 的 SERVER_PORT 时同步修改 frontend 的 VITE_PROXY_TARGET。两者的 API 前缀也应一致。按 Ctrl+C 停止各服务。

## 环境与数据

前后端各自以模块目录为根。配置优先级从高到低为进程变量、`.env.<模式>.local`、`.env.<模式>`、`.env.local`、`.env`、程序默认值。模式为 development 或 production。共享文件仅存公开参数，本机覆盖不提交。生产构建前排查本地覆盖。修改后重启服务，已构建的页面需要重新构建。

平台提供工作台、模块导航、健康检查及项目管理。通过侧边导航或工作台进入 `/#/projects`，可创建、搜索、查看、编辑和选择测试项目。后端通过独立 CLI 进程查询有效工作空间并初始化项目资产目录。静态预览未代理 API 时可能提示连接不可用。独立引擎使用自身 `.env`，默认工作空间为 `../workspace`（相对 `proj/`），通过 `workspace init` 初始化空目录，并可独立配置 projects、reports、runs、.local 路径。详见 [引擎 README](proj/README.md)。历史需求、用例与脚本、报告、登录态仍原地保留于 `proj/` 历史目录，后续执行使用有效工作空间。根级 data 保存项目元数据和相对路径索引，默认 SQLite `data/testpilot.db` 在首次调用项目接口时初始化。logs、scripts 保留为后续平台功能目录。基础启动与健康检查保持独立，项目创建由用户在页面主动触发。

## 项目管理

新建项目填写名称、唯一项目标识（如 `ifec`）和可选描述。创建成功后，工作空间的有效 projects 根下出现项目及共享需求、用例、脚本、页面目录，后端数据库保存稳定项目 ID。公共顶栏支持切换当前项目。若创建未完成，检查引擎与目录权限并使用原参数重试。
