# Proposal

## Why

同一项目的验收、探索和回归报告都以时间命名。排查某次登录测试时，使用者要逐个打开报告才能确认测试类型和主题。

## What Changes

- **BREAKING** 新报告改用 `reports/<项目>/<类型>/<执行时间>_<主题>/`，类型沿用 `acceptance`、`explore`、`regression`。按旧层级扫描报告的工具需要适配。
- 允许显式指定主题，保留原命令的默认运行方式。同名运行分别保存，历史报告原地保留。
- 保持验收和回归共用项目脚本，探索继续使用独立采集入口。
- 同步三个 TestPilot Skill、README 和 AGENTS 中的命令示例及报告定位方式。

## Capabilities

### New Capabilities

- `test-report-directories`: 定义 Web 测试报告的目录命名、运行隔离和历史兼容行为。

### Modified Capabilities

## Impact

涉及 TestPilot 命令入口、报告路径生成、pytest 输出参数和 Skill 写入的摘要。现有报告文件名、项目测试资产和依赖保持不变。
