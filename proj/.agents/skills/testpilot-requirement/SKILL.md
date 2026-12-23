---
name: testpilot-requirement
description: 按需求文档、文本描述或操作流程生成 Web 验收用例并用 Python Playwright 执行。
---

在包含 pyproject.toml 的 TestPilot 根目录工作。先读 AGENTS.md、README.md，命令前缀用 .venv/Scripts/python.exe -m testpilot。

主题明确时按 README 使用 --name，例如 `acceptance demo -k search --name product-search`。记录每次 acceptance 命令打印的报告目录绝对路径，按该路径读取证据并写入 summary.md。复跑单独记录，保留此前摘要，避免按最新修改时间猜测路径。

1. 读取用户指定的需求文件或聊天原文，记录来源。将口述需求整理为 projects/<项目>/requirements/<主题>.md，保留版本，避免覆盖已有需求。默认项目 ifec。
2. 先按需求拆规则，写 cases/<主题>.md。每条用例给出 ID、关联规则、前置数据、步骤和可观察预期。按需要覆盖正常、反向、边界、权限。未规定的行为标记待确认。先展示用例摘要，再继续执行。
3. 用 explore --limit 1 读取实际页面的 explore.json。用 Python Playwright 补充观察弹窗、列表等动态状态。页面只决定操作路径，不能定义预期。复用现有 fixture，在 tests/test_<主题>.py 编写独立 pytest 函数，函数名含主题和用例 ID。page.goto(entry) 打开目标，优先角色、标签和业务断言。无账号或数据时记录阻塞，避免制造假通过。
4. 执行 acceptance <项目> -k <主题>，按 README 传入口。核对收集数量，逐条映射通过、失败、阻塞、未覆盖。保存 summary.md 到本次报告目录，列出证据、待确认项和失败复现流程。保留脚本供回归。
