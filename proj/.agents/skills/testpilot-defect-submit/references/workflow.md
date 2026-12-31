用户要求整理缺陷时，按本次报告选取 goal.json 的 mismatch 场景 id 或 explore.json 的场景标识。只依据业务预期和同次证据整理 JSON，按 proj/README.md 的格式运行 feishu bug draft。对照验收 results.xml 的唯一 testcase 名称或回归 regression.json 的 case_id 时，先区分环境失败与业务断言。缺依据、未覆盖、受阻或规则未明确时列为待核实。原始截图、账号和客户资料限本地。

审核映射后用 feishu bug preview <项目> --draft <文件> 展示字段，按需用 bug link <项目> --draft <文件> 查询相似候选，checked=false 时说明未完成排查。人工选择并确认后执行 bug link <项目> --id <记录ID> --confirm <预览UUID> 或 bug submit <项目> --confirm <预览UUID>。中断后用 bug show <项目> --id <预览UUID> 核对，避免重复新增。
