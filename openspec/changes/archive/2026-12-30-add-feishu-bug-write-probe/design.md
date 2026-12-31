# Design

## Context

「xraymind 质量管理」应用后台显示修改已发布。当前多维表格筛选下可见 base:app:* 等权限，尚无指定表的 API 验证结果。表格中的「Bug 描述」是文本主字段，所给链接是 Wiki 节点，视图可能有筛选。浏览器用户与应用的资源授权相互独立。

## Goals / Non-Goals

仅验证一次模拟新增。保留旧数据，不接模型、不建服务、不在日常测试中发起写入。

## Decisions

1. 拟用 `python -m testpilot feishu probe ifec` 预览。沿用 proj/config 的实际入口 testpilot/config.py 和 workspace check 的项目路径，目标按项目明确配置。应用密钥取自引擎本地环境，使用轮换后的密钥，不接受命令行密钥。
2. 优先用明确的 Base app_token 和 table_id。仅有 Wiki 链接时通过知识库节点接口获取 obj_token，校验对象类型为 bitable；无节点权限提示改用已核实的 Base 标识。不得将节点、应用 ID 或 view 当成表格标识。预览显示表名标签和表 ID，提供者与目标不写死。已知表 ID 时无需遍历其他表、读取缺陷正文或为预览申请额外记录查询权限。
3. 预览生成试验 UUID，保存项目、目标及内容摘要到工作空间本地私有目录。用户核对后用同一命令附加 `--commit <试验UUID>`。核对快照并原子占用该次试验。通过 tenant_access_token 调用 POST /open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records，仅提交文本字段「Bug 描述」，内容为「【TestPilot 联调测试，请忽略】IFEC 单条写入验证 + 试验编号」。不设置状态、优先级和人员，保留表内默认规则。
4. HTTP 成功、业务码为零且存在 data.record.record_id 才报告新增成功。输出记录 ID、试验编号及定位提示。写请求禁用自动重试，同一试验不能再次发送。超时、响应不完整或中断时保留未确认状态，按编号人工核对原表，注意视图过滤。失败只显示阶段、错误码、请求追踪号及脱敏建议，不记录鉴权头、原始响应和密钥。

## Risks / Trade-offs

最小写入不预先要求字段列表权限。字段锁定、应用文档授权或高级权限可能阻止写入；据实际错误提示排查，不能仅凭应用发布状态下结论。先核对表内通知与默认值，真实写入需单独授权。测试记录保留供核对，由表管理员决定是否清理。
