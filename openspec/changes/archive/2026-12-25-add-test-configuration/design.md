# Design

## Context

现有项目管理维护 SQLite 中的项目 UUID、稳定项目标识、资产相对路径和初始化状态。前端公共布局已支持当前项目切换，后端通过独立引擎 CLI 初始化项目目录。引擎使用自己的配置与虚拟环境，并由公共浏览器夹具读取项目级 Playwright 登录态。相关能力见 proposal.md 及现有 project-management、engine-workspace 规范。

## Goals / Non-Goals

**Goals**

- 建立可由未来测试任务直接引用的稳定配置身份与数据接口。
- 维护项目、测试配置、共享资产和本地认证状态之间清晰的归属关系。
- 保证既有 SQLite 数据升级与独立引擎使用方式兼容。

**Non-Goals**

- 测试任务调度、运行记录、需求和用例管理、测试数据集管理。
- 自动登录、账号密码管理、登录态采集或上传、配置删除。
- 应用环境部署、切换被测应用环境和修改历史测试目录。

## Decisions

### 1. 一个项目拥有多条测试配置

项目 ID 关联稳定数据记录，项目标识关联共享资产，配置 ID 关联具体测试设置。

```text
项目 IFEC（project_id, code=ifec）
├── 需求 / 用例 / tests / pages（项目共享）
├── 开发配置（configuration_id=A）
│   └── URL、浏览器、认证方式、描述
└── 生产配置（configuration_id=B）
    └── URL、浏览器、认证方式、描述

有效本机认证目录
└── ifec/
    ├── A/state.json
    └── B/state.json
```

图中 A 和 B 代表不同的 UUID。URL 可以相同，配置名称仅在所属项目范围内唯一。使用项目作为共享资产的归属避免重复维护用例，使用配置 UUID 定位登录态避免改名导致文件失联。测试配置作为独立关系表存储，可供后续任务增加外键或保存运行时配置快照。

### 2. SQLite 模型和升级

新增 `test_configurations` 表。

| 字段 | 含义及规则 |
| --- | --- |
| id | 服务端生成的 UUID，稳定主键 |
| project_id | 所属项目 ID，外键关联 projects.id |
| name | 必填，去除首尾空白，项目内唯一 |
| url | 必填，HTTP/HTTPS，具备有效主机及端口，不含用户凭据 |
| browser_channel | default、chromium、chrome、msedge，默认 default |
| auth_mode | anonymous、storage_state，默认 anonymous |
| description | 可选描述，默认空字符串 |
| created_at、updated_at | 复用项目管理的时间格式 |

数据库层约束 `UNIQUE(project_id, name)`，外键检查对连接启用。复用项目管理的错误格式、UUID、时间处理和连接设置。将现有项目仓储的建表、版本检查与连接逻辑提取为模块共享初始化入口；SQLite 中执行加锁事务，支持 v0→v1→v2 和 v1→v2，完整成功后才更新 user_version。未知的更新版本仍按既有错误策略拒绝。并发初始化重新读取版本，避免重复迁移；并发写入冲突由约束保证。

登录态引用由项目标识和配置 ID 派生，数据库仅存认证方式及配置字段。浏览器状态内容、绝对文件路径、账号和密码不进入数据库；配置选择记录属于客户端界面状态。相比将配置信息保存在项目 JSON 文件中，统一的 SQLite 关系便于使用 HTTP 管理以及约束项目归属，也便于未来测试任务引用。

### 3. HTTP 契约

复用现有项目路由及错误响应风格。

| 方法 | 路径 | 功能 |
| --- | --- | --- |
| GET | /api/projects/{project_id}/test-configurations | 项目配置列表 |
| POST | /api/projects/{project_id}/test-configurations | 创建配置 |
| GET | /api/projects/{project_id}/test-configurations/{configuration_id} | 配置详情 |
| PATCH | /api/projects/{project_id}/test-configurations/{configuration_id} | 编辑可变字段 |
| GET | /api/projects/{project_id}/test-configurations/{configuration_id}/auth-status | 查询登录态状态 |

创建和编辑允许的字段为 name、url、browser_channel、auth_mode、description。服务器统一校验，编辑时拒绝 ID 和项目归属等不可变字段的修改。URL 校验与引擎现有 URL 约束一致，包含有效端口限制；名称冲突返回 409，项目或配置不存在以及跨项目访问返回 404，未就绪项目写入返回明确的 409，非法字段按现有校验错误协议返回。配置列表确定性排序。

配置的数据读写与引擎连通性解耦。登录态状态单独查询，响应包含配置 ID、认证方式、auth_state 和适用的相对引用。匿名配置返回 anonymous 且不调用引擎；storage_state 返回 available、missing、invalid 或 unavailable。状态实时查询，不将文件可用性写入 SQLite。前端根据结果显示中文提示。

### 4. 引擎参数与本地状态隔离

保留有效 workspace、projects、reports、runs、local 的集中配置解析。引擎增加 `--configuration-id` 及 `TP_CONFIGURATION_ID`，按命令行、进程环境变量、引擎 .env 的既有顺序取值，默认未指定。UUID 统一规范化并校验，项目标识使用引擎既有校验。历史的项目级登录态和此前已存在的外部项目仍可由未指定配置的 CLI 访问。

指定 ID 时，认证路径相对于有效 local 根为 `<project-code>/<configuration-id>/state.json`，使用引擎 workspace 路径解析与边界校验，拒绝越界路径、不能安全读取的符号链接及非法身份。认证开启且指定配置时，共用登录态解析和基本结构检查，在分配运行目录、创建报告及启动浏览器前确认文件。缺失或无效直接报错，禁止回退到其他配置或项目登录态。明确匿名时不读任何登录态。未指定配置时继续使用旧有项目级认证逻辑。

在运行环境中传递已解析的配置 ID，公共 browser_context_args 夹具按同一解析规则加载状态。验收、探索、回归均走公共路径，并在结束后恢复运行前的环境变量。报告仍沿用原目录命名规范。

平台在未来执行任务时，可在独立 CLI 中传入项目标识、`--configuration-id`、`--url`、明确的 `--auth` 或 `--no-auth`。浏览器选择 default 表示继承引擎当前有效通道，其他值显式传入 `--channel`。独立 CLI 不依赖平台数据库。

### 5. 登录态状态协议及前后端边界

引擎增加只读命令：

```bash
python -m testpilot auth status ifec --configuration-id <配置UUID> --json
```

命令使用和测试模式相同的有效路径配置，可接受既有工作空间参数。正常完成的状态查询退出码为 0，输出 JSON，例如：

```json
{
  "status": "ok",
  "project": "ifec",
  "configuration_id": "2c5db904-5ff2-4d33-b35e-7d82ba492b38",
  "asset_path": "ifec/2c5db904-5ff2-4d33-b35e-7d82ba492b38/state.json",
  "auth_state": "missing",
  "errors": []
}
```

基本结构检查包括 UTF-8 JSON 对象、cookies 和 origins 数组以及可识别的条目结构；available 仅代表文件存在、可读、满足基本结构，真正登录状态取决于目标站点、有效期及实际浏览器加载结果。路径越界、身份或配置错误使用非零退出码、status=error 和既有 errors 结构。缺少登录态或其父目录时返回 missing，文件占用、权限或无效内容返回 invalid，查询过程不创建文件和目录。

后端在现有 app/adapters/engine 中复用独立进程调用与超时处理，直接调用 auth status，由引擎确定有效路径。现有项目初始化流程中的 workspace() 可自动创建目录，状态查询使用只读调用。验证返回的项目、配置 ID、相对引用、状态枚举和退出协议，避免传播原始 stdout、stderr 或敏感内容。引擎不可用或协议异常时返回可重试的 unavailable 状态。

首期使用已有 Playwright 登录态文件，开发文档说明如何由授权人员在实际 local 目录准备对应文件并查看状态。登录态采集能力未来可复用同一引用。

### 6. 前端交互

添加侧边栏及工作台入口「测试配置」，地址为 /test-configurations。复用已有项目选择、表单和请求状态展示风格。页面提供配置列表、创建与编辑表单、选中配置详情、登录态引用和刷新状态操作。

- 未选择项目时显示选择提示和项目管理入口，选定有效项目后发起所属配置查询。
- 首次进入且存在配置时允许用户明确选择，创建成功自动选中新记录；按项目 ID 记录最近选择的配置 ID 到 localStorage，列表返回后验证该 ID 是否有效。
- 切换项目时立即清理此前项目的展示和表单状态，旧请求通过项目 ID 与请求序号校验，避免覆盖当前项目。保存请求的结果只更新其所属项目，已失效的详情选择清除。
- 配置管理通过 HTTP 请求，登录态状态按需获取并独立显示加载、错误与重试，前端无需读取工作空间。

## Risks / Trade-offs

- SQLite 迁移中断 → 使用事务和版本检查，保留已有数据并验证可重试。
- 同一 URL 和不同身份混淆 → 配置名称与稳定 ID 共同标识，登录态按 ID 隔离。
- 登录态文件过期或内容被修改 → 明确状态查询仅检查文件与结构，实际运行时重新校验，浏览器加载错误明确失败。
- 引擎或本机认证目录不可访问 → 配置元数据操作独立运行，查询异常显示可重试状态。
- 切换项目时异步响应迟到 → 按请求归属、当前项目和序号验证后更新界面。

## Migration Plan

1. 先完成兼容的引擎 CLI 和认证隔离能力。
2. 部署后端，首次打开数据库时执行增量版本升级，保留现有项目和状态；现有项目的配置列表初始为空。
3. 部署前端，通过测试配置页面创建和选择配置，需要认证时按引用准备登录态。
4. 使用临时 SQLite 数据库与独立工作空间从旧版数据库演练升级、冲突和重试。部署前备份现有 SQLite 数据库，回滚应恢复配套版本的代码及备份数据库，已新增的配置记录需在回滚前保留备份。
