# Tasks

## 1. 报告目录分配

- [x] 1.1 在 `testpilot/reporting.py` 实现主题校验和默认值，在 `checks/test_reporting.py` 参数化验证三种模式、筛选回归、显式主题和非法输入。
- [x] 1.2 实现按项目、类型和本地时间排他创建目录。使用临时目录和固定时间验证同秒并发、连续重名、旧报告内容不变及父路径错误处理。
- [x] 1.3 更新 AGENTS.md，核对公共命名逻辑的归属、项目脚本复用约定和报告路径示例与规范一致。

## 2. 命令入口与执行说明

- [x] 2.1 在 `testpilot/__main__.py` 接入可选 `--name` 和目录分配逻辑。通过命令测试确认旧参数组合仍有效，非法主题、验收缺少 -k、探索带 -k 均在创建目录前失败。
- [x] 2.2 统一打印路径、TP_REPORT 和 pytest 输出参数。用替代的 pytest 入口核对 HTML、XML、失败证据路径，验证测试目标、筛选表达式与退出码保持不变。
- [x] 2.3 更新 README.md 的三种命令示例、默认主题、重名序号和历史路径说明，对照命令帮助检查各参数。
- [x] 2.4 更新 `.agents/skills/` 下 testpilot-requirement、testpilot-explore、testpilot-regression 的 SKILL.md，逐项确认命令类型、主题示例和 summary.md 均对应各自运行，复跑不覆盖之前的摘要。

## 3. 离线集成验证

- [x] 3.1 用项目虚拟环境运行 `python -m testpilot`，依次传入 `acceptance demo -k search --name product-search`、`explore demo`、`regression demo` 和 `regression demo -k search`。核对四个输出目录、HTML、XML、探索 JSON 和截图，比较两次搜索用例的标识。
- [x] 3.2 按三个 Skill 的说明交错记录 demo 运行路径并写入各自摘要，核对摘要与对应报告同目录，确认旧版样本路径和文件内容未变。
