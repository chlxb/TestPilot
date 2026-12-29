---
name: testpilot-requirement
description: 按需求文档、文本描述或操作流程生成 Web 验收用例并用 Python Playwright 执行。
---

在引擎 `proj/` 目录工作。先读 AGENTS.md、README.md，Windows 命令前缀用 `.venv/Scripts/python.exe -m testpilot`，macOS/Linux 用 `.venv/bin/python -m testpilot`。先按本次任务的路径配置运行 `workspace check --json`，未初始化时使用相同配置 `workspace init`。从 JSON 取得实际绝对 projects、reports、runs、local 路径。后续命令沿用相同路径选项和环境，项目文件均以有效 projects 路径为基准。

若用户指定测试配置 UUID，所有运行命令沿用 `--configuration-id <UUID>` 与所选 URL、浏览器和 `--auth` 或 `--no-auth`。使用登录态时先运行 `auth status <项目> --configuration-id <UUID> --json`，相对引用为有效 local 下的 `<项目>/<UUID>/state.json`；available 仅表示文件结构可用，缺失或无效需用户准备对应文件。未指定配置时保留原项目级登录态语义。

主题明确时按 README 使用 --name，例如 `acceptance sample --url http://127.0.0.1:8090/login -k search --name product-search --workspace "../测试 空间"`。记录每次 acceptance 命令打印的报告目录绝对路径，按该路径读取证据并写入 summary.md。复跑单独记录，保留此前摘要，避免按最新修改时间猜测路径。

1. 读取用户指定的需求文件或聊天原文，记录来源。确定用户指定的项目；新项目在有效 projects 下创建。将口述需求整理为该项目 requirements/<主题>.md，保留版本，避免覆盖已有需求。
2. 先按需求拆规则，在该外部项目写 cases/<主题>.md。每条用例给出 ID、关联规则、前置数据、步骤和可观察预期。按需要覆盖正常、反向、边界、权限。未规定的行为标记待确认。先展示用例摘要，再继续执行。
3. 用 explore --limit 1 读取实际页面的 explore.json。用 Python Playwright 补充观察弹窗、列表等动态状态。页面只决定操作路径，不能定义预期。复用现有 fixture，在该外部项目 tests/test_<主题>.py 编写独立 pytest 函数，函数名含主题和用例 ID。page.goto(entry) 打开目标，优先角色、标签和业务断言。无账号或数据时记录阻塞，避免制造假通过。
4. 执行 acceptance <项目> -k <主题>，按 README 传入口。核对收集数量，逐条映射通过、失败、阻塞、未覆盖。保存 summary.md 到本次报告目录，列出证据、待确认项和失败复现流程。保留脚本供回归。
