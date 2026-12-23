# 后端约定

先读本目录 README。使用 backend 的 uv 环境。配置统一在 app/core/config.py 读取、转换和校验。禁止记录完整配置或凭据。

app/api 负责路由，app/schemas 定义请求和响应，app/services 放业务规则，app/repositories 处理数据访问。通用工具按职责放 app/utils，枚举放 app/enums。按需要创建目录。后续引擎协议及进程适配放 app/adapters/engine，禁止跨目录导入 proj。修改后执行本模块测试。
