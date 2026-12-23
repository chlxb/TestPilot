# 测试报告目录规范增量

## MODIFIED Requirements

### Requirement: 按项目和测试类型保存报告
系统必须（SHALL）在引擎有效 reports 基目录下按 `<项目>/<类型>/YYYYMMDD-HHmmss_<主题>/` 创建运行目录，使用本地启动时间和命令中的类型，输出实际目录的绝对路径。未独立配置 reports 时使用有效工作空间下的 `reports/`。

#### Scenario: 需求验收
- **WHEN** 有效工作空间为 `../workspace` 且未独立配置 reports，在本地时间 2026 年 12 月 22 日 09 时 30 分 00 秒首次执行 `acceptance demo -k search --name product-search`
- **THEN** 报告目录位于 `workspace/reports/demo/acceptance/20261222-093000_product-search/`，输出该目录的实际绝对路径

#### Scenario: 探索与回归分开
- **WHEN** 对同一项目使用相同主题分别执行 explore 和 regression
- **THEN** 两次报告分别位于有效 reports 基目录的项目 `explore/` 和 `regression/` 下

#### Scenario: 报告基目录独立配置
- **WHEN** reports 独立配置为包含中文、空格或位于其他可访问磁盘的路径
- **THEN** 实际报告目录位于该路径下，项目、类型、时间主题和重名序号规则相同
