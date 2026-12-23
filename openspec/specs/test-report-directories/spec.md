# test-report-directories Specification

## Purpose

让测试人员通过目录名识别 Web 测试所属项目、执行类型、时间和主题，直接定位同一次运行的报告、摘要和证据，并在重复执行后仍能查看原始记录。

## Requirements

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

### Requirement: 主题与测试筛选分离
系统必须（SHALL）接受可选参数 `--name`，显式主题须完整匹配 `[a-z0-9]+(?:-[a-z0-9]+)*`，只用于命名。省略时按执行范围提供默认值。

#### Scenario: 兼容已有命令
- **WHEN** 省略主题并执行验收或带有效 -k 筛选的回归
- **THEN** 主题为 `selected`，原筛选表达式保持不变

#### Scenario: 默认全量回归和探索
- **WHEN** 省略主题并执行无筛选回归或探索
- **THEN** 前者使用 `full`，后者使用 `entry`，目录名不包含入口 URL

#### Scenario: 拒绝无效主题
- **WHEN** 显式传入空字符串、`../login` 或 `Login Page`
- **THEN** 命令返回非零状态并提示主题格式，不创建运行目录或启动测试

### Requirement: 运行记录相互隔离
系统必须（SHALL）保留已有目录及内容，遇到同名时依次追加 `_2`、`_3` 等序号，直到成功创建独立目录。

#### Scenario: 并发重复运行
- **WHEN** 两次同项目、同类型、同主题的运行在同一秒启动且此前没有同名目录
- **THEN** 一次使用原名，另一次追加 `_2`，两次输出互不覆盖

#### Scenario: 旧版报告原地保留
- **WHEN** 项目已有 `reports/demo/20261221-120000-123456/report.html` 并再次执行测试
- **THEN** 旧文件路径和内容保持不变，新报告写入对应类型目录

### Requirement: 本次运行的产物集中保存
系统必须（SHALL）将本次生成的 `report.html`、`results.xml`、失败证据目录 `evidence/` 和探索产物放在同一运行目录。Skill 生成的 `summary.md` 必须写入该次命令输出的路径。

#### Scenario: 探索后另有运行
- **WHEN** 探索完成后、写入探索摘要前又启动一次回归
- **THEN** 探索摘要与本次 `explore.json` 和探索截图同目录，回归报告独立保存

### Requirement: 保持原有测试选择行为
目录调整必须（SHALL）保留验收和回归对同一项目测试脚本的复用，探索仍使用独立采集入口。

#### Scenario: 同一用例用于验收和回归
- **WHEN** 分别执行 `acceptance demo -k search` 和 `regression demo -k search`
- **THEN** 两次收集相同的搜索用例，无需复制脚本

#### Scenario: 主题不能代替筛选
- **WHEN** 执行 `acceptance demo --name search` 缺少 -k，或执行探索时提供 -k
- **THEN** 命令仍拒绝执行并提示参数错误
