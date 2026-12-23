# engine-workspace Specification

## Purpose

让测试引擎在独立安装和执行的情况下，统一管理外部项目、报告、运行文件及本机认证状态的位置，使测试人员可在不同目录和磁盘上使用相同的三种测试模式。

## Requirements

### Requirement: 引擎独立运行
引擎必须（SHALL）继续通过自己的 Python 虚拟环境和 `python -m testpilot` 运行，安装、配置查询、初始化、验收、探索及回归均无需 frontend、backend 或数据库。

#### Scenario: 独立部署
- **WHEN** 只有引擎代码、独立依赖、浏览器及可访问的外部工作空间可用
- **THEN** 可以初始化工作空间并对授权测试站点执行三种测试模式；不启动平台服务或建立数据库连接

### Requirement: 独立配置及优先级
引擎必须（SHALL）仅从自身根目录读取 `.env`，提供无密钥的 `.env.example`，并对同一配置键按命令行、进程环境变量、`.env`、内置默认值的优先级取值。配置错误必须提示相应字段且避免输出凭据。

#### Scenario: 配置逐层覆盖
- **WHEN** `--workspace`、`TP_WORKSPACE` 进程环境变量和引擎 `.env` 中的 `TP_WORKSPACE` 分别设置不同路径，逐次撤去高优先级来源
- **THEN** 按该顺序解析有效工作空间，全部未设置时采用 `../workspace`

#### Scenario: 模块环境隔离
- **WHEN** frontend、backend、当前启动目录及外部工作空间各自存在 `.env`，其中包含与引擎冲突的配置
- **THEN** 引擎只读取自身 `.env`；命令行和进程环境变量仍按优先级生效

#### Scenario: 原有执行参数
- **WHEN** `.env`、进程环境变量及命令行分别设置 URL 或浏览器通道
- **THEN** 有效值遵循同一覆盖顺序；`TP_AUTH` 等已有脚本环境变量也可由引擎 `.env` 提供且进程变量优先

### Requirement: 可独立配置的资产路径
引擎必须（SHALL）支持 `--workspace`、`--projects-dir`、`--reports-dir`、`--runs-dir`、`--local-dir` 及对应的 `TP_WORKSPACE`、`TP_PROJECTS_DIR`、`TP_REPORTS_DIR`、`TP_RUNS_DIR`、`TP_LOCAL_DIR` 环境变量。所有显式相对路径必须以引擎根目录为基准，未指定子目录时采用有效工作空间下的同名目录 `projects`、`reports`、`runs`、`.local`。

#### Scenario: 默认路径
- **WHEN** 所有路径选项均未设置
- **THEN** 工作空间是引擎根目录的 `../workspace`，四个资产目录位于该工作空间下，查询结果为绝对路径

#### Scenario: 混合路径与不同启动目录
- **WHEN** 工作空间使用绝对路径、projects 和 reports 分别使用自定义绝对与相对路径、runs 和 .local 未覆盖，并从不同当前目录以相同配置启动引擎
- **THEN** 分别得到相同的绝对路径，未覆盖项基于有效工作空间，显式覆盖项独立生效

#### Scenario: 特殊字符和跨磁盘路径
- **WHEN** 有效目录包含中文和空格，且 projects、reports、runs 或 .local 分布在不同可访问磁盘或挂载卷
- **THEN** 引擎能够查询、初始化、读取所选项目并将产物写入对应位置，路径不会被按空格拆分或强制限制在同一磁盘

### Requirement: 初始化与合法性检查
引擎必须（SHALL）提供 `workspace init` 和 `workspace check` 命令，接受与测试模式相同的路径配置。初始化创建缺失目录并保留已有文件；检查输出有效绝对路径（支持 `--json`），验证目录可访问性与所需读写权限。有效配置中的目录冲突、文件占用、无法创建或访问的路径必须得到明确诊断。

#### Scenario: 空工作空间初始化
- **WHEN** 对尚未创建目录的有效配置执行 `workspace init` 后再次执行同一命令
- **THEN** 创建所需目录，重复执行成功且不覆盖、复制或删除测试资产

#### Scenario: 非法配置
- **WHEN** 配置的 reports 路径是普通文件、runs 不可写、或两个资产目录解析为同一路径
- **THEN** 初始化或检查以非零状态退出，指出对应路径字段和失败原因；测试模式拒绝启动，不创建报告或执行浏览器测试

#### Scenario: 未初始化及项目缺失
- **WHEN** 所需资产目录尚未初始化，或指定项目在有效 projects 路径中不存在
- **THEN** 测试命令以非零状态退出并提示初始化方式或缺失项目的实际路径，不自动搜索历史资产

### Requirement: 外部项目和公共测试设施
引擎必须（SHALL）从有效 projects 路径定位所选项目及其需求、用例、tests、pages、`exploration.py`、`network.py` 等项目文件，确保验收和回归运行同一 tests 目录，探索使用引擎采集入口。外部项目仍可使用原有 `page`、`entry`、项目 fixture、项目内模块及 `projects.<项目>.*` 导入约定。

#### Scenario: 自定义 projects 根目录
- **WHEN** projects 路径位于引擎之外且最后一级目录名不是 `projects`，所选测试包含项目内公共页面模块和自定义 fixture
- **THEN** 验收与回归均能收集并执行该目录下的测试，公共夹具与导入正常工作

#### Scenario: 外部探索与接口适配
- **WHEN** 所选外部项目提供 `exploration.py` 的 `observe` 和 `network.py` 的 `inspect_json`，探索访问授权页面且获得 JSON 接口响应
- **THEN** 执行该项目的探索探针及接口适配逻辑，在本次探索报告中记录观察和网络结果；没有同名文件时沿用原有通用探索行为

#### Scenario: 外部本地示例
- **WHEN** 有效 projects 目录中自行创建含 `site/` 的 `demo` 项目并执行原有 demo 命令
- **THEN** 本地临时 HTTP 服务提供外部 demo 的站点文件，不读取引擎内历史 demo 页面

### Requirement: 执行文件和本机认证状态隔离
引擎必须（SHALL）在有效 runs 路径下为每次测试分配独立的执行文件目录，pytest 临时文件和运行缓存写入该目录；正式报告及证据按报告规范保存。认证状态从有效 `.local/<项目>/state.json` 获取，保留 `TP_AUTH` 启用语义。

#### Scenario: 并行或重复执行
- **WHEN** 同一项目同时或重复启动测试
- **THEN** 各次运行使用独立的 runs 子目录，临时文件与缓存互不覆盖，报告仍写入指定 reports 路径

#### Scenario: 已配置登录态
- **WHEN** `TP_AUTH=1` 且外部 `.local/<项目>/state.json` 存在有效 Playwright 登录态
- **THEN** 浏览器公共夹具加载该文件；未启用时不加载，缺少外部文件时不搜索历史登录态

### Requirement: Agent 测试工作流使用有效路径
验收、探索和回归 Skill 必须（SHALL）使用引擎查询的实际工作空间路径和相同命令配置定位资产并执行测试。生成或更新的需求、用例、脚本及探索探针必须保存于所选外部项目，摘要写入本次命令输出的报告目录。

#### Scenario: 非默认工作空间的验收与回归
- **WHEN** Agent 对自定义工作空间中的项目生成验收用例并执行，随后对该项目回归
- **THEN** 两次使用同一组外部测试脚本，需求、用例和脚本保存于有效 projects 路径，摘要分别保存到各自的实际报告目录

#### Scenario: 非默认工作空间的探索
- **WHEN** Agent 完成探索并在同一项目补充探索脚本后再次运行
- **THEN** 从有效 projects 路径读取与更新探针，每轮证据与摘要均写入本次报告，不根据历史目录或修改时间猜测位置

### Requirement: 新工作空间启用和历史资产保留
引擎必须（SHALL）直接以新工作空间为默认资产来源，初始化为空的资产目录，不迁移、复制、删除或自动回退读取 `proj/projects`、`proj/reports`、`proj/.local` 历史资产。

#### Scenario: 历史项目同名但外部项目缺失
- **WHEN** 启用空工作空间且引擎旧目录存在同名项目、报告及登录态
- **THEN** 运行报错指出外部项目缺失，历史文件路径及内容保持原样

#### Scenario: 外部项目与旧项目同名
- **WHEN** 外部项目和引擎旧项目同时存在并含不同的脚本、探针或登录态
- **THEN** 仅使用有效外部路径中的文件，产生的运行文件和报告进入新配置目录，历史资产原地保留
