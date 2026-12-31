在引擎 `proj/` 目录工作。先读 AGENTS.md、README.md，Windows 命令前缀用 `.venv/Scripts/python.exe -m testpilot`，macOS/Linux 用 `.venv/bin/python -m testpilot`。先按本次任务的路径配置运行 `workspace check --json`，未初始化时使用相同配置 `workspace init`。从 JSON 取得实际绝对 projects、reports、runs、local 路径。后续命令沿用相同路径选项和环境，项目文件均以有效 projects 路径为基准。

若用户指定测试配置 UUID，所有运行命令沿用 `--configuration-id <UUID>` 与所选 URL、浏览器和 `--auth` 或 `--no-auth`。使用登录态时先运行 `auth status <项目> --configuration-id <UUID> --json`，相对引用为有效 local 下的 `<项目>/<UUID>/state.json`；available 仅表示文件结构可用，缺失或无效需用户准备对应文件。未指定配置时保留原项目级登录态语义。

1. 读取用户指定的需求文件或聊天原文，记录来源。确定用户指定的项目；新项目在有效 projects 下创建。将口述需求整理为该项目 requirements/<主题>.md，保留版本，避免覆盖已有需求。
2. 先按需求拆规则，在该外部项目写 cases/<主题>.md。每条用例给出 ID、关联规则、前置数据、步骤和可观察预期。按需要覆盖正常、反向、边界、权限。未规定的行为标记待确认。先展示用例摘要，仅在请求验收时继续。
