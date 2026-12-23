# Tasks

## 1. 根目录结构与开发规则

- [x] 1.1 在项目外或临时目录记录现有 proj/projects、proj/reports、proj/.local 的相对文件清单和内容哈希，记录缺失目录，确认基线不包含文件正文或凭据且未写入仓库。
- [x] 1.2 在根 README 和 AGENTS.md 明确三个平级模块、接口边界、未来 CLI 适配方式和数据归属。核对 proj/AGENTS.md 原有要求，从根目录与 proj 执行 openspec list --json，确认均指向同一根。
- [x] 1.3 用说明文件预留 workspace、data、logs、scripts，补充根级 .gitignore。在临时 Git 仓库或已有仓库中用 git check-ignore 验证运行数据、虚拟环境、本地覆盖文件被忽略，共享环境文件、说明和锁文件可跟踪。

## 2. 前端基础应用

- [x] 2.1 在 frontend 建立 Vue 3、Vite、TypeScript、Element Plus 最小首页与 npm 锁文件。验证 npm ci、类型检查及开发启动均成功，后端关闭时仍能显示标题。
- [x] 2.2 配置前端三个共享环境文件、类型化配置入口和开发代理。使用隔离样例测试模式切换、逐层覆盖、无效超时及端口，确认错误指出字段且生产构建无需开发代理参数。
- [x] 2.3 编写 frontend/AGENTS.md 和启动说明，标明 API 适配、类型、映射、公共逻辑位置及可公开变量。按说明执行 npm run build 并预览，验证生产标题、重新构建生效且无运行时配置 JSON 请求。

## 3. 后端基础服务

- [x] 3.1 在 backend 创建独立的 Python 3.12、FastAPI、Uvicorn、Pydantic Settings 项目和 uv.lock。用 uv sync --locked 验证解释器位于 backend/.venv，依赖与 proj 隔离。
- [x] 3.2 实现三个后端共享环境文件和集中配置加载。用临时文件验证 APP_ENV 缺省及两种显式模式、覆盖顺序、不同工作目录的路径一致性，以及无效模式、端口和必填字段在监听前报错。
- [x] 3.3 接入启动参数和健康检查。用自动化测试校验默认 GET /api/health 的状态码及响应体，单独启动生产配置确认仅监听本机、关闭调试与重载且未创建数据库或启动引擎。
- [x] 3.4 编写 backend/AGENTS.md 和启动说明，记录配置、路由、服务、数据访问和引擎适配职责。按说明切换 APP_ENV 并重启，确认配置变更生效。

## 4. 跨模块验收

- [x] 4.1 依照根 README 联合启动开发服务，比较直连和代理的健康检查结果，再配套修改端口和代理目标复验。用后端专属的非敏感标记确认前端生产包未包含后端配置。
- [x] 4.2 关闭前后端后，在 proj 原环境运行 python -m testpilot --help 和 checks/test_reporting.py 的 pytest 测试。对比 1.1 基线，确认引擎原资产、历史报告和登录态未变，预留目录无资产副本。
