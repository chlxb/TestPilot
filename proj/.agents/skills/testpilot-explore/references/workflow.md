## 独立 CLI 探索

在引擎 `proj/` 目录工作。先读 AGENTS.md、README.md，Windows 命令前缀用 `.venv/Scripts/python.exe -m testpilot`，macOS/Linux 用 `.venv/bin/python -m testpilot`。先按本次任务的路径配置运行 `workspace check --json`，未初始化时使用相同配置 `workspace init`。从 JSON 取得实际绝对 projects、reports、runs、local 路径。后续命令沿用相同路径选项和环境，项目文件均以有效 projects 路径为基准。

若用户指定测试配置 UUID，所有运行命令沿用 `--configuration-id <UUID>` 与所选 URL、浏览器和 `--auth` 或 `--no-auth`。使用登录态时先运行 `auth status <项目> --configuration-id <UUID> --json`，相对引用为有效 local 下的 `<项目>/<UUID>/state.json`；available 仅表示文件结构可用，缺失或无效需用户准备对应文件。未指定配置时保留原项目级登录态语义。

主题明确时按 README 使用 --name，例如 `explore sample --url http://127.0.0.1:8090/login --limit 1 --name sample-site --workspace "../测试 空间"`。记录每次 explore 命令打印的报告目录绝对路径，按该路径读取证据并写入 summary.md。复跑单独记录，保留此前摘要，避免按最新修改时间猜测路径。

1. 确定授权页面、时间或步数预算。默认单页、最多 10 次只读交互。按 README 运行 explore <项目> --limit 1。只在允许自动访问同源链接的测试环境增加 limit。
2. 读取 explore.json 和截图，从实际控件选择下一步。初扫后继续主动探索，优先筛选、空结果、重置、翻页、打开和关闭弹窗。根据观察补充或调整 有效 projects 下该项目的 exploration.py 中的 observe(page, actions)。按页面特征判断探针是否适用，写入步骤和观察结果，每轮重新运行 explore。不要点击不明操作或提交已有业务数据。
3. 记录每个动作、观察和异常。遇到认证墙、超出范围、重复状态或预算用完即停止。网络异常与产品缺陷分开复核，探索脚本退出 0 不代表业务验收通过。将探索路径、未覆盖项、复现步骤和候选回归用例写入本次报告目录 summary.md。


平台探索要在 actions 中逐条记录真实交互。每条记录填写 title、path（去除 URL 查询参数）、steps、expected、observed、outcome（matched 或 mismatch）。以实际断言填写结果，避免敏感信息。平台任务完成后核对项目下 cases/explore/<任务 ID>.json 与报告的交互证据。只有导航采样时，摘要应明确说明业务交互覆盖范围。
