# TestPilot 0.1 · Python Web 测试

在 Codex 中打开本目录。Codex 负责理解需求、设计用例和选择页面交互，Python 负责运行脚本和采集证据。引擎使用自己的虚拟环境，不依赖前后端服务、数据库或独立模型 API。

## 安装和配置

使用 Python 3.12 与 uv，在 `proj/` 安装依赖：

```powershell
uv sync --locked --cache-dir .uv-cache
$py = '.\.venv\Scripts\python.exe'
& $py -m testpilot --help
```

macOS/Linux 使用 `.venv/bin/python` 替代 Windows 路径。Windows 默认使用已安装的 Edge，其他平台默认为 Chromium。若需要安装 Chromium，执行 `python -m playwright install chromium`（使用本模块虚拟环境）。运行测试可追加 `--channel chromium`。

引擎默认使用 `../workspace`。可将 `.env.example` 复制为本目录的 `.env`，或直接使用命令行和进程变量。优先级从高到低为命令行参数、进程环境变量、`proj/.env`、内置默认值。显式相对路径始终以 `proj/` 为基准；未独立配置的资产目录从有效工作空间派生。

| 命令行 | 环境变量或 `.env` 键 | 默认值 |
| --- | --- | --- |
| `--workspace` | `TP_WORKSPACE` | `../workspace` |
| `--projects-dir` | `TP_PROJECTS_DIR` | 工作空间 `projects` |
| `--reports-dir` | `TP_REPORTS_DIR` | 工作空间 `reports` |
| `--runs-dir` | `TP_RUNS_DIR` | 工作空间 `runs` |
| `--local-dir` | `TP_LOCAL_DIR` | 工作空间 `.local` |
| `--url` | `TP_URL` | 无 |
| `--channel` | `TP_CHANNEL` | Windows 为 msedge，其他平台为 chromium |
| `--auth` / `--no-auth` | `TP_AUTH` | 0 |

`.env` 使用 UTF-8 `KEY=value` 格式，中文、空格和 Windows 反斜线路径推荐用单引号，例如 `TP_REPORTS_DIR='D:\测试 报告'`；命令行也需按当前 shell 对含空格路径加引号。其他项目脚本需要的环境变量也可在本机 `.env` 设置。真实凭据和 `.env` 不提交。

## 初始化及查询工作空间

```powershell
& $py -m testpilot workspace init
& $py -m testpilot workspace check --json
# 使用独立目录，可跨磁盘存储
& $py -m testpilot workspace init --workspace '../测试 空间' --reports-dir 'D:\测试 报告'
& $py -m testpilot workspace check --json --workspace '../测试 空间' --reports-dir 'D:\测试 报告'
```

同一项目的查询、Agent 文件操作和测试执行须使用相同路径选项及环境。查询输出 `workspace`、`projects`、`reports`、`runs`、`local` 的实际绝对路径及检查状态。初始化仅创建目录，重复执行保留已有文件。默认工作空间从空开始，原 `proj/projects`、`proj/reports`、`proj/.local` 的历史资料原地保留；引擎不会自动迁移或回退读取。

## 创建项目与使用 Agent

平台创建项目时通过独立 CLI 初始化归属明确的项目目录。引擎也可独立执行，例如（请为实际项目生成唯一 UUID，并保证工作空间已初始化）：

```powershell
& $py -m testpilot project init sample --project-id 00000000-0000-4000-8000-000000000001 --json
```

命令在有效 projects 路径初始化 `requirements`、`cases`、`tests`、`pages` 并保存项目归属标记。同一 ID 和标识可重复初始化以补齐缺失目录；若同名目录归属无法确认，按错误提示检查冲突后重试，保留已有文件。

在查询所得 projects 目录下创建 `<英文小写项目名>`，其中 `requirements/` 保存需求、`cases/` 保存用例、`tests/test_*.py` 保存验收和回归脚本、`pages/` 保存项目页面模块。可选项目 `conftest.py` 包含项目专属夹具，`exploration.py` 定义 `observe(page, actions)`，`network.py` 定义 `inspect_json(body, item, errors)`。引擎提供 `page`、`entry` 等公共夹具，项目模块可使用 `projects.<项目>.*` 导入约定。

先启动授权的被测 Web 应用，再对自己创建的项目使用以下指令。若会话没有发现技能，明确写“读取 .agents/skills/对应目录/SKILL.md 并执行”。

- `$testpilot-requirement` 根据外部项目 `sample` 的需求或聊天描述生成用例，先展示摘要再实际验收。
- `$testpilot-explore` 探索 `sample` 的授权入口，仅做范围内交互，汇总异常和候选用例。
- `$testpilot-regression` 回归 `sample` 已有的脚本并保留证据与业务预期。

输入可使用文本、Markdown、TXT 或可读取的需求附件，业务预期不明确时列为待确认。指定项目有静态 `site/` 的 `demo` 时，可使用引擎自身的本地临时 HTTP 服务；请先在外部 projects 创建该项目和页面。

## 执行测试

以下 `sample` 项目和应用入口需事先准备：

```powershell
$url = 'http://127.0.0.1:8090/login'
& $py -m testpilot acceptance sample --url $url -k login --name login
& $py -m testpilot explore sample --url $url --limit 2 --name login-page
& $py -m testpilot regression sample --url $url
& $py -m testpilot regression sample --url $url -k login
```

- acceptance 使用 `-k` 选择已有 pytest 脚本，命令本身不调用模型。regression 默认运行所选项目的 tests，可用 `-k` 缩小范围。追加 `--headed` 可观察操作。
- explore 默认访问入口一页。它执行外部项目可选的 `exploration.py`；`--limit 2` 至 30 会跟随可见同源链接，过滤部分高风险名称和查询参数链接。仅在授权隔离测试站点启用，链接过滤无法保证无副作用。动态菜单和复杂操作由 Codex 结合快照补充探针。
- 认证状态保存到有效 local 路径下的 `<项目>/state.json`，使用 `TP_AUTH=1` 或 `--auth` 加载；匿名用例使用 `--no-auth` 或 `TP_AUTH=0`。缺少该配置目录的状态文件时使用匿名上下文。禁止在 URL 中嵌入账号密码。

## 定位测试报告及运行文件

每次测试打印本次报告目录的绝对路径，格式为有效 reports 下的 `<项目>/<类型>/YYYYMMDD-HHmmss_<主题>/`，采用本地时间。同秒同名依次追加 `_2`、`_3`。`--name` 只设置主题，小写英文字母和数字组成，单词之间可用单个连字符。

| 类型 | 默认主题 |
| --- | --- |
| acceptance | `selected`，仍需传入 `-k` |
| explore | `entry` |
| regression | 全量 `full`，指定 `-k` 为 `selected` |

报告目录内保存 `report.html`、`results.xml`、失败证据 `evidence/`，探索另有 `explore.json` 和截图。Skill 将 `summary.md` 保存到本次命令打印的路径。失败可用 `python -m playwright show-trace <trace.zip路径>` 打开证据。有效 runs 目录按项目和模式隔离保存每次运行的 pytest 临时文件与缓存。退出码沿用 pytest，0 表示所选检查通过，5 表示未收集用例。报告可能包含页面及网络数据，请仅在本机保存。

## 引擎自检

在本目录的虚拟环境运行：

```powershell
& $py -m testpilot --help
& $py -m testpilot workspace check --json
& $py -m pytest checks
```

工作空间未初始化时先执行 `workspace init`。引擎自检仅收集 `checks` 中的引擎测试，三种真实模式验证使用独立临时项目与本地测试站点。默认使用平台对应的浏览器，已有 Chrome 时可设置 `TP_VERIFY_CHANNEL=chrome` 执行自检；如需验证跨卷报告存储，可将 `TP_VERIFY_VOLUME` 设置为可写的第二挂载卷路径。
