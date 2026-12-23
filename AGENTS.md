# TestPilot 开发约定

从根 README 开始，进入模块先读该目录的 AGENTS.md 和说明，局部约定优先。根 openspec 统一管理变更，跨模块任务按模块划分并验证联调。

- frontend 通过 HTTP API 与 backend 通信，不读取本机测试资产。
- backend 独立管理依赖。后续引擎集成放在 app/adapters/engine，通过独立 CLI 进程和明确协议调用，禁止直接导入 proj 或共享虚拟环境。
- proj 保持原有 CLI、Skill、项目夹具和报告路径。引擎改动在其虚拟环境中验证。
- 前后端只加载本模块的环境文件。共享文件不得包含密钥。复用已有工具和类型，配置集中校验。
- 当前测试资产仍归 proj。未来 workspace 保存文件，data 保存平台记录和相对路径索引，logs 保存平台日志。迁移需独立规划。
- 变更后运行相应模块 README 的验证命令。联调时检查直连与代理响应，避免修改现有测试资料。
