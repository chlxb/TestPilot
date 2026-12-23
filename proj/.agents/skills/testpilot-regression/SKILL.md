---
name: testpilot-regression
description: 执行已有 TestPilot 回归用例，分析失败并保留证据。
---

在引擎 `proj/` 目录工作。先读 AGENTS.md、README.md，Windows 命令前缀用 `.venv/Scripts/python.exe -m testpilot`，macOS/Linux 用 `.venv/bin/python -m testpilot`。先按本次任务的路径配置运行 `workspace check --json`，未初始化时使用相同配置 `workspace init`。从 JSON 取得实际绝对 projects、reports、runs、local 路径。后续命令沿用相同路径选项和环境，项目文件均以有效 projects 路径为基准。

主题明确时按 README 使用 --name，例如 `regression sample --url http://127.0.0.1:8090/login -k search --name product-search --workspace "../测试 空间"`。记录每次 regression 命令打印的报告目录绝对路径，按该路径读取证据并写入 summary.md。复跑单独记录，保留此前摘要，避免按最新修改时间猜测路径。

1. 确定有效 projects 路径下的项目、入口和用例范围，检查是否涉及写操作和数据准备。按 README 运行 regression <项目>，指定范围时传 -k。核对实际收集数和退出码，零用例、跳过、阻塞不可计为通过。
2. 检查 results.xml、report.html 及 evidence，区分环境、数据、定位器、业务变化。必要时用 explore --limit 1 核实当前结构。仅在授权且语义一致时调整定位器并复跑，保留原失败记录。不得改业务预期、跳过失败项或擅自修改被测产品。
3. 在本次报告目录写 summary.md，列出运行范围、通过率分母、失败 ID、复现步骤、证据和复测结果。
