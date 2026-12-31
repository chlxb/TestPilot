# TestPilot 0.1 · Python Web 测试

在 Codex 中打开本目录。Codex 负责理解需求、设计用例和选择页面交互，Python 负责运行脚本和采集证据。引擎使用自己的虚拟环境，不依赖前后端服务、数据库或独立模型 API。

## 安装和配置

使用 Python 3.12 与 uv，在 `proj/` 安装依赖：

```powershell
uv sync --locked --cache-dir .uv-cache
$py = '.\.venv\Scripts\python.exe'
& $py -m testpilot --help
```

macOS/Linux 使用 `.venv/bin/python` 替代 Windows 路径。Windows 默认使用已安装的 Edge，其他平台默认为 Chromium。若需要安装 Chromium，执行 `python -m playwright install chromium`（使用本模块虚拟环境）。运行测试可追加 `--channel chromium`。

引擎默认使用 `../workspace`。可将 `.env.example` 复制为本目录的 `.env`，或直接使用命令行和进程变量。优先级从高到低为命令行参数、进程环境变量、`proj/.env`、内置默认值。显式相对路径始终以 `proj/` 为基准；未独立配置的资产目录从有效工作空间派生。

| 命令行 | 环境变量或 `.env` 键 | 默认值 |
| --- | --- | --- |
| `--workspace` | `TP_WORKSPACE` | `../workspace` |
| `--projects-dir` | `TP_PROJECTS_DIR` | 工作空间 `projects` |
| `--reports-dir` | `TP_REPORTS_DIR` | 工作空间 `reports` |
| `--runs-dir` | `TP_RUNS_DIR` | 工作空间 `runs` |
| `--local-dir` | `TP_LOCAL_DIR` | 工作空间 `.local` |
| `--url` | `TP_URL` | 无 |
| `--channel` | `TP_CHANNEL` | Windows 为 msedge，其他平台为 chromium |
| `--auth` / `--no-auth` | `TP_AUTH` | 0 |
| `--configuration-id` | `TP_CONFIGURATION_ID` | 无 |

`.env` 使用 UTF-8 `KEY=value` 格式，中文、空格和 Windows 反斜线路径推荐用单引号，例如 `TP_REPORTS_DIR='D:\测试 报告'`；命令行也需按当前 shell 对含空格路径加引号。其他项目脚本需要的环境变量也可在本机 `.env` 设置。真实凭据和 `.env` 不提交。

## 初始化及查询工作空间

```powershell
& $py -m testpilot workspace init
& $py -m testpilot workspace check --json
# 使用独立目录，可跨磁盘存储
& $py -m testpilot workspace init --workspace '../测试 空间' --reports-dir 'D:\测试 报告'
& $py -m testpilot workspace check --json --workspace '../测试 空间' --reports-dir 'D:\测试 报告'
```

同一项目的查询、Agent 文件操作和测试执行须使用相同路径选项及环境。查询输出 `workspace`、`projects`、`reports`、`runs`、`local` 的实际绝对路径及检查状态。初始化仅创建目录，重复执行保留已有文件。默认工作空间从空开始，原 `proj/projects`、`proj/reports`、`proj/.local` 的历史资料原地保留；引擎不会自动迁移或回退读取。

## 创建项目与使用 Agent

平台创建项目时通过独立 CLI 初始化归属明确的项目目录。引擎也可独立执行，例如（请为实际项目生成唯一 UUID，并保证工作空间已初始化）：

```powershell
& $py -m testpilot project init sample --project-id 00000000-0000-4000-8000-000000000001 --json
```

命令在有效 projects 路径初始化 `requirements`、`cases`、`tests`、`pages` 并保存项目归属标记。同一 ID 和标识可重复初始化以补齐缺失目录；若同名目录归属无法确认，按错误提示检查冲突后重试，保留已有文件。

在查询所得 projects 目录下创建 `<英文小写项目名>`，其中 `requirements/` 保存需求、`cases/` 保存用例、`tests/test_*.py` 保存验收和回归脚本、`pages/` 保存项目页面模块。可选项目 `conftest.py` 包含项目专属夹具，`exploration.py` 定义 `observe(page, actions)`，`network.py` 定义 `inspect_json(body, item, errors)`。引擎提供 `page`、`entry` 等公共夹具，项目模块可使用 `projects.<项目>.*` 导入约定。

先启动授权的被测 Web 应用，再对自己创建的项目使用以下指令。若会话没有发现技能，明确写“读取 .agents/skills/对应目录/SKILL.md 并执行”。

- `$testpilot-requirement` 根据外部项目 `sample` 的需求或聊天描述生成用例，先展示摘要再实际验收。
- `$testpilot-explore` 探索 `sample` 的授权入口，仅做范围内交互，汇总异常和候选用例。
- `$testpilot-regression` 回归 `sample` 已有的脚本并保留证据与业务预期。

输入可使用文本、Markdown、TXT 或可读取的需求附件，业务预期不明确时列为待确认。指定项目有静态 `site/` 的 `demo` 时，可使用引擎自身的本地临时 HTTP 服务；请先在外部 projects 创建该项目和页面。

## 执行测试

以下 `sample` 项目和应用入口需事先准备：

```powershell
$url = 'http://127.0.0.1:8090/login'
& $py -m testpilot acceptance sample --url $url -k login --name login
& $py -m testpilot explore sample --url $url --limit 2 --name login-page
& $py -m testpilot regression sample --url $url
& $py -m testpilot regression sample --url $url -k login
```

- acceptance 使用 `-k` 选择已有 pytest 脚本，命令本身不调用模型。regression 默认运行所选项目的 tests，可用 `-k` 缩小范围。追加 `--headed` 可观察操作。
- explore 默认访问入口一页。它执行外部项目可选的 `exploration.py`；`--limit 2` 至 30 会跟随可见同源链接，过滤部分高风险名称和查询参数链接。仅在授权隔离测试站点启用，链接过滤无法保证无副作用。动态菜单和复杂操作由 Codex 结合快照补充探针。
- 认证开启时，未指定配置 ID 的既有命令仍使用有效 local 下的 `<项目>/state.json`（缺失时匿名）。指定配置 UUID 时使用 `<项目>/<配置UUID>/state.json`，缺失或无效会在执行前报错。匿名用例使用 `--no-auth` 或 `TP_AUTH=0`。禁止在 URL 中嵌入账号密码。

### 配置级登录态

在有效 local 目录对应的项目及配置 UUID 子目录准备已授权的 Playwright storage_state JSON 文件（cookies 与 origins），文件名为 state.json。可通过平台测试配置页面取得相对引用，使用以下命令检查文件并指定配置执行：

```powershell
$configuration = '00000000-0000-4000-8000-000000000001'
& $py -m testpilot auth status sample --configuration-id $configuration --json
& $py -m testpilot regression sample --url $url --configuration-id $configuration --auth
```

状态 available 表示文件可读且基本结构有效，missing 表示未准备，invalid 表示文件异常。查询只读且不验证站点登录有效期；实际执行重新检查。认证文件包含敏感数据，仅在本机有效 local 保存。

## 定位测试报告及运行文件

每次测试打印本次报告目录的绝对路径，格式为有效 reports 下的 `<项目>/<类型>/YYYYMMDD-HHmmss_<主题>/`，采用本地时间。同秒同名依次追加 `_2`、`_3`。`--name` 只设置主题，小写英文字母和数字组成，单词之间可用单个连字符。

| 类型 | 默认主题 |
| --- | --- |
| acceptance | `selected`，仍需传入 `-k` |
| explore | `entry` |
| regression | 全量 `full`，指定 `-k` 为 `selected` |

报告目录内保存 `report.html`、`results.xml`、失败证据 `evidence/`，探索另有 `explore.json` 和截图。Skill 将 `summary.md` 保存到本次命令打印的路径。失败可用 `python -m playwright show-trace <trace.zip路径>` 打开证据。有效 runs 目录按项目和模式隔离保存每次运行的 pytest 临时文件与缓存。退出码沿用 pytest，0 表示所选检查通过，5 表示未收集用例。报告可能包含页面及网络数据，请仅在本机保存。

## 引擎自检

在本目录的虚拟环境运行：

```powershell
& $py -m testpilot --help
& $py -m testpilot workspace check --json
& $py -m pytest checks
```

工作空间未初始化时先执行 `workspace init`。引擎自检仅收集 `checks` 中的引擎测试，三种真实模式验证使用独立临时项目与本地测试站点。默认使用平台对应的浏览器，已有 Chrome 时可设置 `TP_VERIFY_CHANNEL=chrome` 执行自检；如需验证跨卷报告存储，可将 `TP_VERIFY_VOLUME` 设置为可写的第二挂载卷路径。

## 飞书 Bug 表单条写入试验

探针只依赖应用鉴权、目标表新增权限以及使用 Wiki 时的节点读取权限。正式业务另按操作核对字段读取、记录查询、附件上传和更新权限。应用接口权限与表内可编辑范围分别检查。探针不会加载正式业务映射。

仅用于已初始化并带项目归属标记的项目。独立运行，不随验收、探索或回归触发。先确认应用已发布包含「新增记录」或「查看、评论、编辑和管理多维表格」的权限，且应用身份对目标文档、数据表及文本字段「Bug 描述」有写权限。启用高级权限时还需检查角色。无需查询已有记录。参见飞书[新增记录](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/create)。

仅在本机创建 `proj/.env.feishu`（Git 忽略），使用轮换后的密钥。进程同名环境变量优先。不要把密钥写入命令行、普通测试配置或共享文件。项目配置前缀使用项目标识的大写形式。

新项目使用 `TP_FEISHU_<项目>_APP_ID` 和 `TP_FEISHU_<项目>_APP_SECRET`，同一项目的多个表别名共用该应用。按项目填写 TABLE_NAME、TABLE_ID 和 APP_TOKEN 或 WIKI_URL。使用 probe 时还要设置同前缀的 PROBE_FIELD 指向实际文本列。业务字段映射按项目分别审核。只有 IFEC 兼容下方旧凭据键和原试验字段。若设置了任一项目凭据键，必须同时配置另一项。

```dotenv
TP_FEISHU_APP_ID=
TP_FEISHU_APP_SECRET=
TP_FEISHU_IFEC_TABLE_NAME=Bug 管理
TP_FEISHU_IFEC_TABLE_ID=
TP_FEISHU_IFEC_APP_TOKEN=
TP_FEISHU_IFEC_WIKI_URL=
```

表 ID 取链接的 table 参数。优先填写经核实的 Base app_token，预览全程离线。不要填应用 ID、Wiki 节点或 view。若留空，则填含匹配 table 的完整飞书 Wiki 链接，预览与提交都要以应用身份[读取节点](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/get_node)，仅接受 bitable。无节点权限时可改填经核实的 Base 标识。表名是本地标签，预览不证明实际写权限。

在 proj 下执行预览。

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m testpilot workspace check --json
& $py -m testpilot feishu probe ifec
```

与表管理员核对表 ID、模拟文本、默认值、通知和自动化。获得明确授权后，执行预览输出的带 `--commit <试验UUID>` 命令。仅新增一条带编号的「Bug 描述」，其他字段沿用表内规则。成功后按 record_id 和编号核对原表，注意视图筛选。记录留给管理员处理。

预览摘要和占用标记保存在有效 local 目录的 feishu-probes 下。同一编号在该工作空间内只允许一次写请求。非零退出时检查阶段、错误码和追踪号。超时、中断或缺少记录 ID 时结果未确认，先按编号核对原表，禁止清除标记或换编号盲目重发。离线检查使用 `& $py -m pytest checks/test_feishu_probe.py`。

## 平台探索执行协议

可独立执行 `python -m testpilot explore sample --url <URL> --execution-id <UUID> --no-auth`。指定执行身份后 runs 下使用 `sample/explore/run-<UUID>/execution.json` 保存版本化执行清单，包含相对报告索引、阶段、退出码和 no_findings/findings/unavailable 结果。重复执行 ID 会被拒绝。报告命名及常规 CLI 的退出码保持原语义。

平台管理的项目可额外传入 `--project-id <UUID>` 验证项目归属；受控模式 `--wait-start` 需调用者持有标准输入管道，发送一行 `START <execution-id>` 并保持管道打开直至执行结束。许可前关闭管道不会开始测试。完成探索且有待核实异常时依然返回 pytest 退出码 1，由 execution.json 的 findings 表示完整探索发现。

## 探索候选用例

平台探索提供项目 ID 和执行 ID。完整采集后，引擎把候选用例写入有效 projects 下的 `<项目>/cases/explore/<执行 ID>.json`。普通页面采样可生成访问巡检或异常复核。业务交互由项目的 `exploration.py` 在 `observe(page, actions)` 中执行。记录每项真实检查的 title、path、steps、expected、observed 和 outcome（matched 或 mismatch），只填写可供评审的脱敏文字。记录异常时同时触发断言，确保任务报告捕获异常。旧式动作记录仍保留在 explore.json 中。

平台直接运行 CLI。Agent 依据快照选择交互并编写探针，之后的相同任务可复用该探针。仅有导航记录时，覆盖范围限于实际采样。

探针可以额外记录项目内稳定的 `scenario_key`（例如 `explore.limit`）、`module`（探索测试）和 `types`（边界值、输入校验的字符串数组）。保持场景键稳定，修改业务预期后由平台重新送审。旧版候选继续按原始步骤和预期识别。提示字段只使用字母、数字、汉字、下划线、点和短横线，避免在步骤中填入凭据。

## 单条回归检查验证

先通过 `workspace check --json` 核对工作空间。由 Codex 在有效项目 tests 内编写一条独立 pytest 检查，核对该项目用例管理显示的正式 ID、行为修订和授权目标。在引擎独立环境运行以下命令，使用所属配置的真实参数。

```sh
python -m testpilot regression sample --project-id <项目UUID> --verify-case <正式UUID> --revision 1 --node tests/test_search.py::test_search --url <入口> --configuration-id <配置UUID> --no-auth
python -m testpilot regression sample --project-id <项目UUID> --catalog --json
```

验证运行只收集对应节点。只有真实成功或断言失败生成可核对记录，失败仍须复核并保留证据。清单查询只读取项目验证文件及脚本摘要。回到用例管理核对节点、修订、验证结果和报告后确认关联。步骤、预期或脚本发生实质变化时重新验证。

## 平台精确回归

使用引擎独立环境运行 `python -m testpilot workspace check --json`，沿用返回的有效路径。Codex 在有效项目 tests 下按获批步骤验证单节点，示例为 `python -m testpilot regression sample --project-id <项目UUID> --verify-case <正式UUID> --revision 1 --node tests/test_search.py::test_search --configuration-id <配置UUID> --url <授权入口> --no-auth`。登录态配置先查 auth status，再用 --auth。核对实际报告和断言后，在用例管理确认关联。

平台回归使用 `--selection --execution-id <任务UUID> --wait-start`。适配器在许可通道发送一行限定长度的 JSON 和启动许可，精确比对用例、修订、验证身份、节点和摘要。缺少任一选中项时整批停止。CLI 单独执行仍可用全量或 -k。按实际输出的报告路径读取 regression.json、results.xml、report.html 和 evidence。逐输入检查用 observe_value 记录脱敏的标签、预期与观察。按原始 ID 清单核对五种状态，只有全通过才可声明回归通过。中断时保留局部证据，按本次真实目录写 summary.md。

## 需求原件传输

在 proj 独立环境执行 `python -m testpilot workspace check --json`。仅在隔离目录用以下 Python 示例检查协议，路径可以含中文与空格。

```python
import hashlib, json, subprocess, sys, tempfile, uuid
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    pid, asset = str(uuid.uuid4()), str(uuid.uuid4())
    body = "导出订单".encode()
    def cli(*args, data=b""):
        return subprocess.run([sys.executable, "-m", "testpilot", *args, "--json", "--workspace", folder],
                              input=data, capture_output=True, check=True).stdout
    cli("workspace", "init")
    cli("project", "init", "trial", "--project-id", pid)
    flags = ["trial", "--project-id", pid, "--asset-id", asset, "--sha256", hashlib.sha256(body).hexdigest()]
    meta = json.loads(cli("materials", "put", *flags, data=body))
    header, _, content = cli("materials", "read", *flags).partition(b"\n")
    assert json.loads(header) == meta and content == body
```

put 从标准输入接收至多 20 MiB 原始字节，同一项目和资产 ID 只允许重试相同内容。read 返回单行 JSON 头、换行和指定长度原件。归属、目录或摘要错误退出 2 并返回错误 JSON。相对索引基于有效 projects，原件保存在项目 requirements/managed 内。平台由后端登记资料，独立示例仅验证传输。

## 目标探索会话

平台工作器为每项任务加载本项目的 testpilot-explore Skill。Agent 读取目标原文、已判定的场景、上一步及可复核的页面观察，自行决定下一步。结构化动作由后端经引擎私有标准输入发送，浏览器保留本次会话。独立 CLI 自由探索及快速巡检沿用原命令。

平台使用 explore 的 --goal-session、--wait-start 和版本 3 的任务、项目、配置身份、入口和快照摘要。核对 START 与本次执行 UUID 后才访问入口。入口步骤为 0，后续按 version、seq、command 递增，以 execution.json 内的相对索引及 step-N.json 核验观察。页数、操作数和耗时用于报告。Agent 决定何时 finish，单步浏览器超时与工作器断开保留可核对记录。

例如同一工作台的待办入口，目标「只测本菜单，跨菜单就返回」和「进入订单管理核对状态」可产生不同操作。未指定菜单策略时按目标和实际反馈判断。

如有明确的测试账号授权，在 workspace check 返回的 local 下由用户准备 项目标识/配置UUID/别名.credentials.json，仅有 username 和 password 字符串，限制文件访问权限。表单只填别名，credential 动作只填字段名。独立登录态 state.json 只读。动态页面仅使用脱敏文本证据。默认只读，仅在授权隔离环境使用，交互动作限于明确测试数据。异常写入、外部认证和无法确认的步骤须停止对应场景。

### 场景封存和候选

运行清单的 evidence 按序号关联 step-N.json，goal.json 和 summary.md 放在同一次报告目录。示例 `{"id":"validation","steps":"点击校验","expected":"需要填写","observed":"需要填写","evidence":[2],"outcome":"matched"}`。matched 或 mismatch 并且有业务依据和本次证据的场景生成 interaction，scenario_key 使用 goal.validation 等场景引用。单纯采样、待确认和未覆盖项只留在报告。有效项目 cases/explore 下的任务文件摘要随清单封存，平台据此核验后交给人工评审。

## 飞书多维表格操作

在 proj 运行 `.\.venv\Scripts\python.exe -m testpilot feishu schema ifec` 读取目标表字段。追加 `--tables` 只列数据表。两个命令分别需要读取字段和列出数据表权限，已知表 ID 可以跳过列表。writable 为 null 表示接口未说明写权限。结构读取不查询业务记录。

按 ID 回查和条件查询需要相应记录读取权限，新增及更新分别需要新增、编辑权限和表内授权。截图上传需要素材上传权限及目标文档编辑权限，仅随确认的业务提交执行。单文件上限 20 MiB，逐文件保存回执，失败可能留下未关联素材。

### 按报告整理 Bug

用 `feishu schema ifec --alias default` 返回的项目 ID、表 ID 和 Base 摘要替换 examples/feishu 下模板的占位符，配置实际字段。保存至有效 projects/ifec/integrations/feishu/default.json。其他别名使用本地环境前缀 TP_FEISHU_TARGET_4_IFEC_QA_ 等，4 为项目标识长度，QA 为别名大写。用 `feishu mapping check ifec --alias default` 检查，审核后追加 `--approve <signature>`。选项需匹配唯一非空标签。类型 1、3、4、17 分别绑定文本、单选、多选和截图。

以下命令在 proj 使用 `.\.venv\Scripts\python.exe -m testpilot` 前缀。草稿保存在本机。运行 `feishu bug draft ifec --draft draft.json` 核对来源，按实际报告替换示例。

```json
{"report":"explore/本次报告目录","case":"P02","source":"explore.json","title":"空提交时脚本异常","category":"business","steps":["打开新建","留空提交"],"basis":"P02 验收规则","expected":"显示提示且无脚本异常","actual":"页面脚本异常","evidence":["P02.png"],"attachments":[]}
```

验收例使用 report 为 acceptance/实际目录、source 为 results.xml、case 为唯一用例名。回归例使用 regression/实际目录、regression.json 和实际 case_id。环境错误填 category 为 environment。evidence 为本次报告内相对路径，attachments 只选其中核准外发的脱敏截图。

### 提交与恢复

依次执行 `feishu bug preview ifec --draft draft.json`，核对目标、字段内容、选定文件和表内通知后执行 `feishu bug submit ifec --confirm <预览 UUID>`。用 `feishu bug show ifec --id <预览 UUID、报告相对目录或记录 ID>` 查看回执。多表均加 --alias。草稿和证据仅在本地使用，只有映射后的字段及预览中列出的附件会外发。

- verified 表示回查相符。pending 表示已有 ID，show 只重新读取，不能再次新增。
- rejected 表示明确拒绝，修正后重新预览，用新编号提交并追加 --resume。文件清单及摘要相同可复用已保存的上传回执。
- uploading 或 unknown 表示上传中断或写入未确认。停止发送，按目标、时间、描述查找远端记录，核对后人工关联。不得清空 local 下的回执或用新编号绕过。

### 查询、关联与复测

以下命令在 proj 运行，使用正式映射。link --draft 按同表标题包含关系列出候选 ID，checked=false 表示查询失败，不能据此认定不存在重复。核对业务模块、场景及原始记录后，明确选择 link 或 submit。关联只写本机回执。

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m testpilot feishu bug link ifec --draft draft.json
& $py -m testpilot feishu bug link ifec --id <记录ID> --confirm <本次预览UUID>
& $py -m testpilot feishu bug show ifec --id <记录ID>
& $py -m testpilot regression ifec -k <已审核用例>
& $py -m testpilot feishu bug retest ifec --id <记录ID> --draft retest.json
& $py -m testpilot feishu bug retest ifec --confirm <复测预览UUID>
```

用新报告中的实际引用准备 retest.json。origin 来自 show 的 finding。若使用普通回归生成的 results.xml，case 填唯一 testcase 名称。

```json
{"origin":"原始发现ID","report":"regression/实际新目录","source":"regression.json","case":"实际用例ID","category":"business","evidence":["results.xml"]}
```

状态字段配置为 3，使用 source=status，optional=true。ready 表示待测试，passed 和 failed 分别代表通过与仍复现对应的目标值。用户核对独立报告的复测依据并确认预览后才可执行最后一条命令。回写只改状态列，复读与写入之间仍有并发窗口。unknown、pending 或冲突时须核对飞书原表及本机 local/feishu-bugs 下的 .update 回执。

## 模块入口

在 proj 运行 `.venv/Scripts/python.exe -m testpilot workspace check --json` 查看路径。cli/main.py 分派命令，cli/arguments.py 管理公共参数。core/config.py 以 proj 为引擎根解析配置，core/workspace.py 管理工作空间。原 config 和 workspace 导入继续有效。

需求文本和 Markdown 可通过 requirements.Requirement.load 载入，AcceptanceCase 记录操作与预期。testing/runner.py 统一调度验收、精确回归和探索。testing/exploration 校验会话动作并生成候选，testing/regression 维护检查目录与清单。reporting 负责报告命名，旧脚本仍可导入 testpilot.fixtures。

### 新项目离线准备

在临时项目目录下创建 integrations/feishu，将 examples/feishu/compact.json 复制为 default.json。只替换项目 UUID、表 ID、Base 摘要和实际字段规则。通过 feishu schema 获取真实结构后再核对，未确认前只保留草稿。应用凭据只写入本模块本地 .env.feishu，使用项目专属前缀。示例不含人员标识，人员列不得从其他项目复制。草稿可附 project_id 和 project 供交叉检查。

### 原生 Skill 与平台升级

从 proj 中选择 testpilot-requirement 设计用例，testpilot-acceptance 执行验收，testpilot-explore 探索，testpilot-regression 回归。需要缺陷管理时单独选择 testpilot-feishu-mapping、testpilot-defect-submit 或 testpilot-defect-retest。组合请求传递同一项目、配置、报告位置和授权范围，提交与更新各自需要明确授权。

发布前排空探索会话，备份引擎和后端同版本副本。配套部署后核对 ENGINE_ROOT 下 testpilot-explore/references 的 common.md 和 platform.md，再做临时会话验证。回退时同时恢复两个副本，保留工作空间与回执，不重放写入。
