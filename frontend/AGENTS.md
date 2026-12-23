# 前端约定

src/router/navigation.ts 统一维护菜单、具名路由和工作台入口，路由决定当前位置。公共外框归 src/layouts，桌面折叠状态归 src/stores，窄屏抽屉状态留在布局。新增入口同步补充 tests 下的导航测试。

先读本目录 README。页面放 src/views，公共组件放 src/components，常量和枚举放 src/constants、src/enums，类型放 src/types。HTTP 封装和响应适配归 src/api，通用函数归 src/utils，组合逻辑归 src/composables。按实际需求创建模块。

在 src/config 集中校验与导出公开配置。页面不读取原始环境变量、不访问工作空间、不直连引擎。所有 VITE_ 值按公开信息处理。提交前执行 npm test 和 npm run build。

项目管理统一使用 src/api/projects.ts 与 src/stores/project.ts，当前项目 ID 由公共布局选择并校验。后续页面使用该项目身份关联业务数据。
