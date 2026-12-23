---
name: testpilot-explore
description: 自由探索测试范围内的网页、交互和异常，输出候选用例。
---

在包含 pyproject.toml 的 TestPilot 根目录工作。先读 AGENTS.md、README.md，命令前缀用 .venv/Scripts/python.exe -m testpilot。

主题明确时按 README 使用 --name，例如 `explore demo --limit 1 --name demo-site`。记录每次 explore 命令打印的报告目录绝对路径，按该路径读取证据并写入 summary.md。复跑单独记录，保留此前摘要，避免按最新修改时间猜测路径。

1. 确定授权页面、时间或步数预算。默认单页、最多 10 次只读交互。按 README 运行 explore <项目> --limit 1。只在允许自动访问同源链接的测试环境增加 limit。
2. 读取 explore.json 和截图，从实际控件选择下一步。初扫后继续主动探索，优先筛选、空结果、重置、翻页、打开和关闭弹窗。根据观察补充或调整 projects/<项目>/exploration.py 的 observe(page, actions)，参考 demo。按页面特征判断探针是否适用，写入步骤和观察结果，每轮重新运行 explore。不要点击不明操作或提交已有业务数据。
3. 记录每个动作、观察和异常。遇到认证墙、超出范围、重复状态或预算用完即停止。网络异常与产品缺陷分开复核，探索脚本退出 0 不代表业务验收通过。将探索路径、未覆盖项、复现步骤和候选回归用例写入本次报告目录 summary.md。
