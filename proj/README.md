# TestPilot 0.1 · Python Web 测试

在 Codex 中打开本目录。Codex 负责理解需求、设计用例和根据页面选择下一步。Python 运行已生成的脚本，采集浏览器证据。无需独立模型服务、API Key、MCP 或全局 Python 包。

## 在 Codex 中使用

先启动被测 Web 应用。可直接复制下列任一条指令。若当前会话没有发现项目技能，明确写“读取 .agents/skills/对应目录/SKILL.md 并执行”。

- $testpilot-requirement 根据 projects/demo/requirements/search.md 生成用例并执行 demo 项目验收。
- $testpilot-requirement IFEC 入口 http://127.0.0.1:8090/login，账号和密码都为空时点击登录，应同时显示两项必填提示。先生成用例，再实际验证。
- $testpilot-explore 探索 IFEC 的 http://127.0.0.1:8090/login，仅做本页非提交交互，汇总异常和候选用例。
- $testpilot-regression 在 http://127.0.0.1:8090/login 回归 IFEC 匿名登录页，分析失败，保留业务预期。

输入可用聊天文本、Markdown、TXT 或 Codex 可读取的需求附件。业务预期不明确时列为待确认。需求和用例分别在 projects/<项目>/requirements、cases，测试脚本在 tests。demo 为离线示例，IFEC 登录页用例是参考当前前端推导的初始样例。

## PowerShell

在项目根目录且提示符已有 `(.venv)` 时，直接运行：

```powershell
python -m testpilot regression demo
```

`-m` 后填模块名 `testpilot`，不要加路径前缀 `.\`。运行测试无需 pip。若需要 pip，激活项目虚拟环境后可运行 `python -m ensurepip --default-pip`。后续同步依赖时用 `uv sync --locked --inexact --cache-dir .uv-cache` 保留额外安装的 pip。

本机已准备 .venv。换机器时在本目录执行 `uv sync --locked --cache-dir .uv-cache`。Windows 默认使用已安装的 Edge。没有 Edge 时用 `.\.venv\Scripts\python.exe -m playwright install chromium`，运行测试追加 `--channel chromium`。

```powershell
$py = '.\.venv\Scripts\python.exe'
# 自带本地临时 HTTP 服务，无需 IFEC
& $py -m testpilot acceptance demo -k search --name product-search
& $py -m testpilot explore demo --limit 2 --name demo-site
& $py -m testpilot regression demo
& $py -m testpilot regression demo -k search --name product-search

# 用实际开发地址替换入口
$url = 'http://127.0.0.1:8090/login'
& $py -m testpilot acceptance ifec --url $url -k login
& $py -m testpilot explore ifec --url $url
& $py -m testpilot regression ifec --url $url
```

- acceptance 用 -k 选择 Codex 已生成的 pytest 用例，命令本身不调用模型。regression 默认运行项目 tests，可用 -k 缩小范围。追加 --headed 可观察操作。
- explore 默认访问入口一页。先检查项目 exploration.py，入口将自动执行其中的 observe(page, actions)。可选 --limit 2 到 30 还会跟随可见同源链接，过滤部分高风险名称和带查询参数的链接。仅在允许访问的隔离测试站点启用，链接过滤无法保证无副作用。动态菜单和复杂操作由 Codex 结合快照补充探针。页面采样无法覆盖所有延迟请求。
- 除 demo 外也可设置 TP_URL。需要登录时可使用专属测试账号生成 Playwright storage_state 保存到 .local/<项目>/state.json，设置 TP_AUTH=1 加载。匿名用例请关闭该变量。不要填写生产凭据或在 URL 嵌入密钥。
- 新项目创建 projects/<英文小写项目名>/tests/test_*.py，复用 page 和 entry 夹具。项目特有业务码检查可参考 projects/ifec/network.py。

## 定位测试报告

每次命令打印本次运行的绝对路径。目录格式为 `reports/<项目>/<类型>/YYYYMMDD-HHmmss_<主题>/`，采用本地时间。例如 `reports/demo/acceptance/20261222-093000_product-search/`。同秒同名时依次追加 `_2`、`_3`。旧报告保留在 `reports/<项目>/<时间>/`，扫描历史报告时需兼顾两种层级。

可选参数 `--name` 只设置目录主题，使用小写英文字母和数字，单词之间可用单个连字符。省略时使用下列默认值。

| 类型 | 默认主题 |
| --- | --- |
| acceptance | `selected`，仍需传入 -k |
| explore | `entry` |
| regression | 全量为 `full`，传入有效 -k 时为 `selected` |

目录内有 report.html 和 results.xml。探索另有 explore.json 和截图，异常需复核。Skill 将 summary.md 写到对应命令打印的目录。失败留存 evidence，可用 `& $py -m playwright show-trace <trace.zip路径>` 打开。退出码遵循 pytest，0 表示所选检查通过，5 表示未收集到用例。报告可能包含页面及网络数据，请仅在本地保存。
