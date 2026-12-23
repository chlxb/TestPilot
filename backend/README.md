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

WORKSPACE_ROOT、DATABASE_PATH、LOG_DIR、ENGINE_ROOT 均相对 backend 解析，仅预留路径。测试使用 `uv run python -m pytest -q`。如 pytest 的默认用户缓存不可写，可追加 `--basetemp "$env:TEMP/tp-$(New-Guid)"`，每次使用新目录。
