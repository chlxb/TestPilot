# Proposal

## Why

TestPilot 的引擎入口、测试流程、飞书读写和项目规则相互引用，修改一个业务容易影响其他流程。平台还依赖探索 Skill 的标题和 Codex 实现细节，增加了独立维护业务指令和更换模型的成本。

## What Changes

- 保留现有部署与进程边界，在引擎内部按业务拆分模块，明确公共基础能力、CLI 装配、兼容入口和依赖方向。
- 分离缺陷跟踪、飞书通用能力、项目适配与工作空间配置，确保确定性操作可脱离 AI 执行。
- 沿用 Codex 原生目录，每个独立操作使用自己的 Skill，业务模块分别维护指令、输入输出和评估场景。保留原有入口的使用方式。
- 平台显式读取探索指令，通过可替换的决策接口调用现有 Codex 实现。保持浏览器动作校验与执行权限不变。
- 分阶段迁移，通过兼容测试和依赖检查防止模块重新耦合。

## Capabilities

### New Capabilities

- `agent-skill-workflows`：用户可单独选择需求、验收、探索、回归及缺陷相关操作，按明确的输入输出交接，平台仅加载探索所需规则。

### Modified Capabilities

无。保留已有 CLI、平台协议、工作空间、报告及飞书操作的外部约定。

## Impact

涉及 `proj/testpilot`、`proj/.agents/skills`、`proj/checks`、后端引擎适配器、任务执行服务及对应测试和说明。前端、HTTP API、SQLite 结构、历史资产和已审核映射无需迁移。与尚未归档的 `add-goal-driven-exploration` 和 `add-feishu-bug-tracking` 对齐，原变更的验收状态独立保留。
