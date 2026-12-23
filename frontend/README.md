# TestPilot 前端

根地址进入工作台。路由采用 Hash 模式，例如 `/#/execution/regression` 可直接打开和刷新。桌面点击顶栏左侧按钮折叠或展开菜单，刷新后恢复展开。小于 768px 时通过同一按钮打开导航，选择页面或按 Escape 关闭。可用 Tab 和 Enter 浏览入口。项目管理提供创建、搜索、查看、编辑、重试和选择入口。测试执行等后续业务模块显示功能说明。

在 src/router/navigation.ts 维护入口，src/layouts 组织公共布局，src/stores 管理跨页状态。npm test 覆盖配置、导航、布局状态与健康响应。

开发代理将 /api/health 转给后端。顶栏在首次加载时检查一次，失败后可点击重试。状态仅表示管理后端在检查时是否可用。静态预览没有开发代理，连接不可用时仍可浏览页面。

在 frontend 使用 Node.js 22.13+ 和 npm。运行 `npm ci` 后用 `npm run dev` 启动开发服务。默认 http://127.0.0.1:5173 显示开发标题，后端可独立启动。

`npm test` 检查配置，`npm run typecheck` 检查类型。`npm run build` 执行类型检查并按 production 构建 dist，`npm run preview` 预览生产标题。预览仅用于检查静态页面，生产环境需自行将 /api 路径转给后端。

Vite 加载本目录 .env 和 .env.development 或 .env.production。本地覆盖和优先级见[根说明](../README.md)。VITE_APP_TITLE 为页面标题，VITE_API_BASE_URL 为同源路径，VITE_API_TIMEOUT 单位为毫秒。开发时 VITE_DEV_PORT 和 VITE_PROXY_TARGET 决定端口和代理目标。修改后重启开发服务或重新构建生产包。任何 VITE_ 值都可能出现在客户端，禁止放置凭据。

## 项目管理

从侧边导航或工作台进入 `/#/projects`。新建项目填写名称、唯一标识及可选描述，成功后自动设为当前项目。项目标识创建后固定，名称和描述可编辑。公共顶栏可切换已就绪项目，浏览器刷新后恢复经过接口校验的项目 ID。

项目列表、详情、创建及编辑通过后端 `/api/projects` 接口完成。创建未完成时可通过列表重试，表单失败时保留原信息。项目数据库记录和共享工作空间由后端及独立引擎管理。
