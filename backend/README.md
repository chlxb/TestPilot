# TestPilot 后端

在 backend 使用 Python 3.12 和 uv，执行 `uv sync --locked`。后端独立使用本目录 .venv。用 PowerShell 选择启动模式。

```powershell
$env:APP_ENV = 'development'
uv run python -m app.main
# Ctrl+C 停止后切换模式
$env:APP_ENV = 'production'
uv run python -m app.main
```

APP_ENV 由进程提供，缺省为 development。开发默认开启调试及代码重载，生产默认关闭。配置文件覆盖顺序见[根说明](../README.md)。修改环境文件后重启服务。SERVER_HOST、SERVER_PORT 和 API_PREFIX 决定监听地址及路由。默认访问 http://127.0.0.1:8800/api/health ，响应为 `{"status":"ok"}`。

WORKSPACE_ROOT、DATABASE_PATH、LOG_DIR、ENGINE_ROOT 均相对 backend 解析。项目 API 首次使用时按 DATABASE_PATH（默认 ../data/testpilot.db）初始化 SQLite 项目表，健康检查保持独立。ENGINE_ROOT 用于定位引擎独立虚拟环境，项目资产以引擎 workspace check 的实际 projects 路径为准。测试使用 `uv run python -m pytest -q`。如 pytest 的默认用户缓存不可写，可追加 `--basetemp "$env:TEMP/tp-$(New-Guid)"`，每次使用新目录。

## 项目管理

前端通过 `/api/projects` 查询及创建项目，`GET /api/projects/{id}` 查询详情，`PATCH /api/projects/{id}` 修改名称和描述。创建请求包含 `name`、`code`、可选 `description`；标识与项目 ID 创建后固定。项目记录以 `ready` 表示已创建，`provisioning` 表示创建未完成。

创建项目通过独立引擎执行目录初始化，失败时保留未完成记录供相同参数重试。项目资产路径索引相对于引擎生效的 projects 根，已有目录冲突时需先确认归属与配置。项目查询在引擎暂时不可用时仍可执行。
