# TestPilot 后端

在 backend 使用 Python 3.12 和 uv，执行 `uv sync --locked`。后端独立使用本目录 .venv。用 PowerShell 选择启动模式。

```powershell
$env:APP_ENV = 'development'
uv run python -m app.main
# Ctrl+C 停止后切换模式
$env:APP_ENV = 'production'
uv run python -m app.main
```

APP_ENV 由进程提供，缺省为 development。开发默认开启调试及代码重载，生产默认关闭。配置文件覆盖顺序见[根说明](../README.md)。修改环境文件后重启服务。SERVER_HOST、SERVER_PORT 和 API_PREFIX 决定监听地址及路由。默认访问 http://127.0.0.1:8800/api/health ，响应为 `{"status":"ok"}`。

WORKSPACE_ROOT、DATABASE_PATH、LOG_DIR、ENGINE_ROOT 均相对 backend 解析。项目 API 首次使用时按 DATABASE_PATH（默认 ../data/testpilot.db）初始化 SQLite 项目表，健康检查保持独立。ENGINE_ROOT 用于定位引擎独立虚拟环境，项目资产以引擎 workspace check 的实际 projects 路径为准。测试使用 `uv run python -m pytest -q`。如 pytest 的默认用户缓存不可写，可追加 `--basetemp "$env:TEMP/tp-$(New-Guid)"`，每次使用新目录。

## 项目管理

前端通过 `/api/projects` 查询及创建项目，`GET /api/projects/{id}` 查询详情，`PATCH /api/projects/{id}` 修改名称和描述。创建请求包含 `name`、`code`、可选 `description`；标识与项目 ID 创建后固定。项目记录以 `ready` 表示已创建，`provisioning` 表示创建未完成。

创建项目通过独立引擎执行目录初始化，失败时保留未完成记录供相同参数重试。项目资产路径索引相对于引擎生效的 projects 根，已有目录冲突时需先确认归属与配置。项目查询在引擎暂时不可用时仍可执行。

## 测试配置

首次访问数据库时自动在事务内将旧版项目表升级为版本 2，并保留已有项目记录。每个就绪项目可独立维护多条配置。使用 `/api/projects/{project_id}/test-configurations` GET 列表、POST 创建，追加 `/{configuration_id}` GET 详情、PATCH 编辑。字段为 name、url、browser_channel（default、chromium、chrome、msedge）、auth_mode（anonymous、storage_state）、description。跨项目访问返回 404，同项目名称冲突及未就绪项目写入返回 409，非法字段返回 422。

详情路径追加 `/auth-status` 查询认证状态。匿名无需调用引擎，其他模式通过独立 CLI 的 auth status 实时查询相对引用和状态。状态 unavailable 时可重试，配置 CRUD 仍可执行。登录态文件由引擎有效 local 路径管理，详见引擎 README。

## 探索测试任务

数据库版本 4 为每个任务记录浏览器显示方式，旧任务默认无界面运行。通过 `/api/projects/{project_id}/test-tasks` GET 列表、POST 创建（request_id UUID、configuration_id、name、可选 mode=explore 和 page_limit=1～30、可选布尔字段 headed，默认 false）；追加 /{task_id} GET 详情，追加 /cancel 或 /rerun POST 取消或重新执行（重新执行传新 request_id）。任务执行使用单后台工作器，配置快照在提交时冻结。重复提交标识返回原任务。TASK_TIMEOUT_SECONDS 默认 1800，超时停止受控进程树。正常关闭时中断活动任务，重启核对原执行身份及清单后恢复队列。单实例部署。

任务状态与探索结果分别记录；completed/findings 表示采集完整且有待核实异常。配置级登录态从有效 local 读取，缺失时任务失败。工作器由已初始化任务库或首次提交启动，健康检查保持独立。

## 测试报告

`/api/projects/{project_id}/test-reports` GET 实际报告列表，追加 /{task_id} 获取报告详情与可用产物 ID，再追加 /artifacts/{artifact_id} 查看截图或下载报告。仅允许任务关联的相对报告路径下的已知产物；工作空间变化或文件缺失时历史索引仍可查询。不会自动导入历史报告。

## 探索候选用例

`GET /api/projects/{project_id}/test-cases` 返回当前项目已完成探索任务的候选用例 items 和校验失败文件数 invalid_files。后端通过引擎工作空间定位项目，校验项目标记及用例文件的项目、任务身份。相同类别、页面、标题、步骤和预期合并显示，取最近一次观察并累计次数。历史任务缺少候选文件时跳过。

## 用例评审

GET 项目下的 `test-cases?q=搜索&module=项目管理&types=搜索&state=pending` 可筛选候选。重复 types 取并集。查询时补录已完成探索的有效记录，重复查询保留观察次数。GET `test-cases/{候选ID}` 查看 sources 和 history。POST `test-cases/{候选ID}/reviews` 示例为 `{"version":1,"action":"reject","reason":"超出范围"}`。edit、submit、approve 可传 draft（title、steps、expected、module、types）；return 和 reject 必须填写 reason，restore 恢复，link 提交 related_id 和 related_version 确认关联。版本过期返回 409，参数无效返回 422，跨项目返回 404。

### 关联已验证检查

正式评审后从 test-cases 取得 case_id 和 revision。Codex 在引擎目录按引擎 README 的独立验证命令验证相应版本。GET 列表返回 available_check、binding、executable 和 unavailable_reason。通过 PUT `test-cases/{候选ID}/binding` 提交 `{"case_version":1,"verification_id":"列表中该项的验证 UUID"}`。验证失效请核对业务版本和脚本后重新运行验证，再刷新并确认。关联冲突返回 409，同一节点仅能关联一个正式用例。分类修改保留有效关联，行为变化重新验证。

## 回归任务

SQLite 版本 7 兼容原探索队列与报告。升级前停止领取、等待在途引擎退出，按 DATABASE_PATH 备份 SQLite。回退时停服并单独保留新版数据库和工作空间备份，配套恢复升级前的服务及数据库副本。迁移失败自动回滚，支持再次启动。

POST 项目下的 test-tasks，示例字段如下。用例管理中 case_id 对应正式身份，case_version 对应提交版本。

```json
{"request_id":"00000000-0000-4000-8000-000000000001","name":"页数回归","mode":"regression","headed":true,"configuration_id":"当前项目配置ID","case_ids":["00000000-0000-4000-8000-000000000002"],"versions":{"00000000-0000-4000-8000-000000000002":2}}
```

提交时在同一事务中冻结有序清单和配置，重复请求沿用原标识。等待时引擎检查变化会整批阻止。GET 终态任务下 rerun-preview 获取当前配置和原有清单的最新关联，核对后把 confirmation 和新 request_id 一起 POST 到 rerun。任务详情按 cases 查询本次快照。请求与绑定均按项目校验，账户登录态由引擎独立读取。

### 回归报告

按项目 GET test-reports/{任务ID}，results 对应清单顺序，observations 保存分输入观察，截图按返回的任务范围产物标识取得。按通过、失败、跳过、阻塞、未执行分别计数。完整任务以清单总数为通过率分母，实际执行数只计通过与断言失败。若运行中断或缺少可信的部分证据，参考 file_status 提示。后端校验本次清单和结果摘要，凭据留在引擎本机目录。对照历史时以 rerun_of 回查原任务快照，按 case_id 对齐。


## 需求资料

在已有就绪项目下使用 `/api/projects/{项目ID}/requirement-batches`。GET 列表返回 limits，默认每次 20 项、单项 20 MiB、共 80 MiB，通过 MATERIAL_COUNT、MATERIAL_BYTES、MATERIAL_TOTAL 配置。文字使用 UTF-8，支持 txt、md、png、jpg、jpeg、pdf、docx。上传以原始字节计数。

以下示例需要临时工作空间和隔离库中的项目。将项目地址换成该项目直连接口。

```python
import hashlib, uuid, httpx
root = "http://127.0.0.1:8800/api/projects/<项目ID>/requirement-batches"
data = "导出当前页".encode()
key = str(uuid.uuid4())
plan = {"request_id":key, "items":[{"name":"聊天","kind":"text",
        "size":len(data),"digest":hashlib.sha256(data).hexdigest()}]}
upload = httpx.post(root+"/uploads",json=plan).raise_for_status().json()
url = root+"/uploads/"+key
aid = upload["uploads"][0]["asset_id"]
httpx.put(url+"/"+aid, content=data).raise_for_status()
batch = httpx.post(url+"/publish").raise_for_status().json()
assert httpx.get(f"{root}/{batch['id']}/versions/1/sources/{aid}").content == data
```

补传使用新的 request_id、batch_id、base（当前清单版本），更正项带 replaces（原资料 id）。写入中断按原请求 ID 和原始字节重试，已经发布的清单可重新取得。内容或版本冲突先核对当前清单。备份时停写并配套保存配置指向的数据库和有效项目 requirements/managed 目录，恢复后检查项目标记和摘要，历史手工资料原地保留。


## 需求评审与版本

将项目接口后缀改为 `/requirements`。以下代码接续资料示例，base 使用响应中的 edit，v1、v2 是批准时分配的业务版本。编辑用 PUT /{id} 传 base、document，去掉服务端 confirmed 和标准 revision。过期冲突返回 409，先重新获取详情比对再决定。无法核实来源时先修复原件，处理疑问并逐项确认后批准。

```python
ref = dict(batch_id=batch["id"], version=1, source=aid, location="第1段")
doc = dict(title="订单导出", module="订单", description="导出当前页", sources=[ref],
           criteria=[dict(id=str(uuid.uuid4()), condition="导出", expected="只导出当前页", sources=[ref])])
url = root.replace("requirement-batches","requirements")
r = httpx.post(url,json=doc).raise_for_status().json()
item = url + "/" + r["id"]
for action in ["submit","return","submit","confirm","approve","revise"]:
    payload = dict(base=r["edit"],action=action)
    if action=="return":
        payload["reason"]="请再次核对来源"
    if action=="confirm":
        payload["criterion"]=doc["criteria"][0]["id"]
    r=httpx.post(item+"/reviews",json=payload).raise_for_status().json()
assert r["version"]==1 and r["stage"]=="draft"
assert httpx.get(item).json()["versions"][0]["document"]["title"]=="订单导出"
```

资料批次和需求分别编号。多个草稿可引用原件的同一版本。归档用 archive，未关闭的修订须完成审核；归档后用 ?stage=archived 查询历史。


## 验收标准覆盖

按项目 GET requirement-cases，q 搜索正式用例 ID 或名称，module、kind 过滤模块和类型。选中已确认需求后 GET requirements/{id}/versions/{version}/coverage。POST 同一路径传 action（link、unlink、review）、base（最新 edit）、criterion（标准 UUID）、case_id 及 case_version。变更成功刷新详情和 edit。只有现行确认版本可维护关系，复核时核对标准与正式行为修订。

GET requirements?gap=uncovered 可按缺口筛选。counts 只计该版标准总数 total，每项只归一组。uncovered 无关联，review 需复核，ready 有可用检查，waiting 检查待验证，unknown 暂不可核实。详情保留每条用例的原因、旧绑定业务依据及复核事件。统计不反映通过率。用隔离库运行 `uv run python -m pytest -q tests/test_requirements.py` 核对五条标准的计数、脚本失效与版本继承。

## 按目标探索

停止工作器并等待已有运行结束后，备份配置指向的 SQLite（使用 SQLite backup）与有效工作空间再升级。数据库版本 9 沿用已有快照，新记录标识 local-skill-v1。原等待领取和已领取仍排队的旧目标均需核对后重新启动。回退前先停止会话，另存新版库和证据，再一起恢复旧库、工作空间及配套服务。

以下示例中的 repo 为 TaskRepository，pid 和 config 来自同一就绪的临时项目。HTTP POST /api/projects/{pid}/test-tasks 使用相同请求字段。URL 默认取配置，允许同源 Hash 路由。操作次数和耗时只作统计。使用匿名覆盖仅影响本次。

```python
from uuid import uuid4
from app.schemas.task import TaskCreate

request = TaskCreate(request_id=str(uuid4()), configuration_id=config["id"],
                     name="登录提示", mode="goal_explore",
                     goal={"url":config["url"], "objective":"检查必填提示", "anonymous":True})
record, created = repo.submit(pid, request)
assert created and record["state"] == "queued"
assert any(t["id"] == record["id"] for t in repo.list(pid))
```

### 本机工作器

用启动后端的账号检查 `codex --version` 和 `codex login status`，确保 PATH 可找到支持受限非交互执行的 Codex CLI，登录有效并且可访问模型。检查 ENGINE_ROOT/.agents/skills/testpilot-explore/SKILL.md、独立引擎环境与浏览器通道。桌面模式需要可见桌面。重启服务后提交，详情显示启动诊断，可核对快照后重试。

工作器按入队顺序分配一个名额，启动独立浏览器。每轮通过临时只读 Codex 进程加载同一份平台 Skill、冻结目标、场景和近期脱敏观察。进程只通过私有标准输入输出传递决策，接口层移除旧领取和事件地址。平台校验回执、执行身份、序号、授权和证据，禁止在日志中记录模型输入、网页正文或凭据。取消后确认所管进程退出再释放队列。入口和浏览器等待超时、Codex 单轮失联均有独立诊断，历史快照中的上限仅用于回查。服务恢复时核验身份和清单，缺少可靠终态时保留部分证据，重跑需重新确认。

在 backend 运行 `.venv/bin/python -m pytest -q`。设置 TP_REAL_SKILL=1 可在隔离临时项目使用真实本机 Codex 测试，需 Chrome 和当前账号可用的模型连接。

### 临时测试站验收

在 backend 独立环境运行以下命令。临时库、项目、报告目录和测试身份由测试创建。普通测试不访问真实 Codex。以下联调会使用已登录的本机模型并打开本机测试浏览器，网页用例还需要 frontend 已安装依赖、受支持的 Node 版本和桌面 Chrome。可用 `-k real_branches`、`-k real_login` 或 `-k real_web_launch` 单独复核。

```sh
TP_REAL_SKILL=1 .venv/bin/python -m pytest tests/test_goal.py -q -s -k 'real_' --tb=short
```

每轮浏览器动作需要真实决策和观察，运行时间取决于模型响应。页面已确认的点击、填写及提交只执行一次。未收到本轮决策时，工作器允许对同一份观察重连一次。连接失败时先检查运行账号下的 CLI 登录状态、网络、代理与证书。查看已有证据后从任务详情确认重跑。

### 场景报告与来源

任务状态和业务结论独立。GET /api/projects/{项目}/test-reports/{任务} 返回 goal.steps、goal.scenarios、goal.counts。matched、mismatch、pending、blocked、uncovered 依次表示符合预期、不符合预期、预期待确认、执行受阻与未覆盖。证据示例为 `{"evidence":[2],"observed":"需要填写","source":"user","outcome":"matched"}`。按本次报告 seq 查找已脱敏的引擎步骤。partial 表示缺少完整证据，禁止据此声明目标全部符合。

已完成的目标任务按摘要验真后进入用例同步。sources 下的 task_id 对应来源报告，original.scenario_key 的 goal. 前缀后是本次场景 ID。重复读取沿用原登记与人工评审。运行检查使用 `uv run python -m pytest -q tests/test_goal.py tests/test_cases.py tests/test_tasks.py`。

### 探索决策接口

TaskWorker 的 provider_factory 接收引擎目录并创建一个会话。默认实现为 Codex。decisions.py 定义状态、登录检查、开始、轮询、关闭接口。每次开始只接收任务 ID、经过筛选的观察和进程登记回调。轮询返回 None 表示仍在等待，有结果时返回非空动作列表。Disconnected 只允许在未收到动作时重连一次。TurnError 表示该轮决策失败，外部诊断码由适配器保留。引擎继续验证动作。

exploration.py 负责加载指令、组装请求和核对回执，codex.py 负责受限进程和厂商错误。替换测试提供方可参考 tests/test_goal.py 的 TestExplorer 与 Decisions，无需改动引擎协议或 Skill。升级时配套更新 proj 下的探索资源，先排空会话。
