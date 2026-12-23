# TestPilot

单机 Web 测试平台的基础工程。三个模块独立安装、独立启动，根目录统一维护 OpenSpec。

| 模块 | 入口 | 责任 |
| --- | --- | --- |
| [frontend](frontend/README.md) | npm run dev | Vue 3 页面与开发代理 |
| [backend](backend/README.md) | uv run python -m app.main | FastAPI 服务和环境配置 |
| [proj](proj/README.md) | .venv/Scripts/python.exe -m testpilot --help | 独立 Agent 测试引擎 |

## 本机联调

准备 Node.js 22.13+、npm、uv 和 Python 3.12。在根目录打开两个 PowerShell 终端。

```powershell
# 终端一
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

平台提供工作台、模块导航和健康检查。静态预览未代理 API 时可能提示连接不可用。未来后端通过独立 CLI 进程及约定的输入输出适配引擎。现有需求、用例与脚本在 proj/projects，报告在 proj/reports，登录态在 proj/.local。根级 workspace、data、logs、scripts 仅预留，启动平台不会迁移资料、创建数据库或执行测试。
