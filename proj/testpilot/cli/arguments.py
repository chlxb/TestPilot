import argparse


def make_parser():
    parser = argparse.ArgumentParser(description="TestPilot · Web 测试")
    parser.add_argument("mode", choices=["regression", "explore", "acceptance", "workspace", "project", "auth", "materials", "feishu"])
    parser.add_argument("project", help="项目名，或 workspace/project/auth 子命令")
    parser.add_argument("project_code", nargs="?", help="project init 或 auth status 使用的项目标识")
    parser.add_argument("--asset-id", help="资料版本 UUID，materials put/read 使用")
    parser.add_argument("--sha256", help="原件摘要")
    parser.add_argument("--configuration-id", help="测试配置 UUID")
    parser.add_argument("--project-id", help="项目初始化或受控探索的项目 UUID")
    parser.add_argument("--execution-id", help="探索执行 UUID")
    parser.add_argument("--goal-session", action="store_true", help="平台目标会话")
    parser.add_argument("--wait-start", action="store_true", help="等待调用者发送启动许可")
    parser.add_argument("--workspace", help="工作空间根目录")
    for name in ("projects", "reports", "runs", "local"):
        parser.add_argument(f"--{name}-dir", dest=name, help=f"独立 {name} 目录")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出工作空间、项目初始化或登录态查询结果")
    parser.add_argument("--url")
    parser.add_argument("-k", help="pytest 用例表达式")
    parser.add_argument("--name", help="报告主题，例如 product-search，仅影响目录名")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--channel")
    parser.add_argument("--auth", action=argparse.BooleanOptionalAction, default=None,
                        help="启用或禁用本机登录态")
    parser.add_argument("--limit", type=int, choices=range(1, 31), default=1, metavar="1..30")
    parser.add_argument("--selection", action="store_true", help="通过平台管道接收精确回归清单")
    parser.add_argument("--catalog", action="store_true")
    parser.add_argument("--verify-case")
    parser.add_argument("--revision", type=int)
    parser.add_argument("--node")
    return parser
