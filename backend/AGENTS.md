# 后端约定

先读本目录 README。使用 backend 的 uv 环境。配置统一在 app/core/config.py 读取、转换和校验。禁止记录完整配置或凭据。

app/api 负责路由，app/schemas 定义请求和响应，app/services 放业务规则，app/repositories 处理数据访问。通用工具按职责放 app/utils，枚举放 app/enums。按需要创建目录。引擎协议及进程适配放 app/adapters/engine，禁止跨目录导入 proj。修改后执行本模块测试。

项目元数据通过 app/repositories/project.py 按 DATABASE_PATH 持久化；项目创建服务根据引擎初始化结果确认 ready 状态。项目 ID 与标识保持稳定。

探索决策契约和提供方放 app/adapters/engine，服务依赖契约。业务指令归探索 Skill，进程适配器处理鉴权、超时和错误转换。
