import argparse
from datetime import datetime
import json
import sys
from uuid import UUID
from urllib.parse import urlsplit

import pytest

from .checks import ExactChecks, catalog, check_spec, record_check
from .execution import Execution, wait_start
from .candidates import save_candidates
from .config import ConfigError, ENGINE_ROOT, load_config
from .reporting import create_report_dir, report_topic
from .runtime import run_environment
from .workspace import ProjectInitError, Workspace, is_link


ROOT = ENGINE_ROOT


def make_parser():
    parser = argparse.ArgumentParser(description="TestPilot · Web 测试")
    parser.add_argument("mode", choices=["regression", "explore", "acceptance", "workspace", "project", "auth", "materials"])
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


def workspace_command(args, config):
    paths = {}
    try:
        workspace = Workspace.from_config(config)
        paths = workspace.paths()
        if args.project == "init":
            workspace.init()
        else:
            workspace.check()
    except ConfigError as error:
        if args.json:
            print(json.dumps({**paths, "status": "error", "errors": [
                {"field": error.field, "message": error.reason}
            ]}, ensure_ascii=False))
        else:
            print(str(error), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({**paths, "status": "ok", "errors": []}, ensure_ascii=False))
    else:
        for name, value in paths.items():
            print(f"{name}: {value}")
    return 0


def project_failure(args, error):
    if args.json:
        print(json.dumps({"status": "error", "errors": [{
            "code": getattr(error, "code", "workspace_error"),
            "field": error.field, "message": error.reason
        }]}, ensure_ascii=False))
    else:
        print(str(error), file=sys.stderr)
    return 2


def project_command(args, config):
    try:
        if args.project != "init" or not args.project_code or not args.project_id:
            raise ProjectInitError("project", "请使用 project init <项目标识> --project-id <UUID>", "invalid_project")
        workspace = Workspace.from_config(config)
        path = workspace.init_project(args.project_code, args.project_id)
    except ConfigError as error:
        return project_failure(args, error)
    result = {"status": "ok", "project_id": args.project_id, "project": args.project_code,
              "projects": str(workspace.projects), "asset_path": path.name, "errors": []}
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print("项目目录", path)
    return 0


def auth_command(args, config):
    try:
        if args.project != "status" or not args.project_code or not config.configuration_id:
            raise ConfigError("auth", "请使用 auth status <项目标识> --configuration-id <UUID>")
        workspace = Workspace.from_config(config)
        path, state = workspace.auth_status(args.project_code, config.configuration_id)
    except ConfigError as error:
        return project_failure(args, error)
    result = {"status": "ok", "project": args.project_code, "configuration_id": config.configuration_id,
              "asset_path": path.relative_to(workspace.local).as_posix(), "auth_state": state, "errors": []}
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"登录态：{result['asset_path']} ({state})")
    return 0


def validate_url(project, value, parser):
    if project == "demo":
        if value:
            parser.error("demo 仅运行本地示例，请取消 URL 设置")
        return
    try:
        url = urlsplit(value)
        valid = url.scheme in ("http", "https") and url.hostname and url.username is None
        if url.port is not None and not 1 <= url.port <= 65535:
            valid = False
    except ValueError:
        valid = False
    if not valid:
        parser.error("请使用 --url 指定测试入口，不要包含账号密码")


def main(argv=None):
    parser = make_parser()
    args = parser.parse_args(argv)
    if args.mode == "workspace" and args.project not in ("init", "check"):
        parser.error("workspace 子命令仅支持 init 和 check")
    if args.mode == "materials":
        from .materials import command
        if not args.json or args.execution_id or args.wait_start or args.selection or args.catalog:
            parser.error("请使用 materials put/read <项目标识> --project-id UUID --asset-id UUID --sha256 摘要 --json")
        try:
            return command(args, load_config(vars(args), engine_root=ROOT))
        except ConfigError as error:
            return project_failure(args, error)
    if args.asset_id or args.sha256:
        parser.error("资料参数仅用于 materials")
    verify = any(value is not None for value in (args.verify_case, args.node, args.revision))
    if args.selection:
        if (args.mode != "regression" or not args.execution_id or not args.wait_start or not args.project_id
                or not args.configuration_id or args.k or args.name or args.limit != 1 or verify or args.catalog):
            parser.error("受控回归需要执行、项目与配置身份，禁止额外选择器")
    if args.catalog or verify:
        if args.mode != "regression" or not args.project_id or args.execution_id or args.wait_start or args.k:
            parser.error("验证和查询需要 regression、项目身份和独立运行模式")
        if args.catalog == verify or (verify and not (args.verify_case and args.node and args.revision)):
            parser.error("请选择 --catalog 或同时提供 --verify-case、--node、--revision")
    if ((args.mode not in ("project", "auth") and args.project_code is not None)
            or (args.mode != "project" and args.project_id is not None and not (args.mode == "explore" and args.execution_id) and not (args.catalog or verify or args.selection))):
        parser.error("项目初始化参数仅用于 project init")
    if args.execution_id or args.wait_start:
        if (args.mode != "explore" and not args.selection) or not args.execution_id:
            parser.error("受控执行仅支持 explore 并需要 --execution-id")
        try:
            if str(UUID(args.execution_id)) != args.execution_id:
                raise ValueError
            if args.project_id and str(UUID(args.project_id)) != args.project_id:
                raise ValueError
        except (ValueError, TypeError):
            parser.error("执行 ID 和项目 ID 必须为规范 UUID")
    if args.mode not in ("workspace", "project", "auth") and args.json and not args.catalog:
        parser.error("--json 仅用于 workspace、project 或 auth")
    try:
        config = load_config(vars(args), engine_root=ROOT)
    except ConfigError as error:
        if args.mode in ("project", "auth"):
            return project_failure(args, error)
        if args.mode == "workspace" and args.json:
            print(json.dumps({"status": "error", "errors": [
                {"field": error.field, "message": error.reason}
            ]}, ensure_ascii=False))
            return 2
        parser.error(str(error))
    if args.mode == "workspace":
        return workspace_command(args, config)
    if args.mode == "project":
        return project_command(args, config)
    if args.mode == "auth":
        return auth_command(args, config)

    if args.catalog:
        try:
            ws = Workspace.from_config(config)
            ws.check()
            ws.verify_project(args.project, args.project_id)
            result = catalog(ws, ws.project(args.project), args.project_id)
        except (ValueError, OSError):
            print(json.dumps({"status": "error", "errors": [{"code": "invalid_catalog"}]}))
            return 2
        print(json.dumps({"status": "ok", "errors": [], "project_id": args.project_id, **result}))
        return 0

    if args.mode == "acceptance" and not args.k:
        parser.error("验收请用 -k 指定 Codex 已生成的用例")
    if args.mode == "explore" and args.k:
        parser.error("探索请用 --url 指定入口")
    validate_url(args.project, config.url, parser)
    if args.selection:
        from .regression import read_selection, resolve_selection
        try:
            selection = read_selection(sys.stdin.buffer, args, config)
        except (ValueError, TypeError, RecursionError):
            parser.error("回归清单无效或身份不匹配")
    if args.goal_session:
        from .goal import read_start
        if args.mode != "explore" or not (args.project_id and args.configuration_id and args.wait_start):
            parser.error("目标会话需要平台执行身份")
        try:
            goal = read_start(sys.stdin, args, config)
        except (ValueError, TypeError, KeyError):
            parser.error("目标许可或快照不匹配")
    elif args.wait_start and not wait_start(args.execution_id):
        return 2
    try:
        topic = report_topic(args.mode, args.k, args.name)
        workspace = Workspace.from_config(config)
        workspace.check()
        project = workspace.project(args.project)
        if args.project_id:
            workspace.verify_project(args.project, args.project_id)
        if args.selection:
            specs = resolve_selection(workspace, project, args.project_id, selection)
            topic = report_topic(args.mode, None, "selected")
        if verify:
            spec = check_spec(project, args.project_id, args.verify_case, args.revision, args.node)
        if args.mode != "explore" and not (project / "tests").is_dir():
            raise ConfigError("project", f"找不到测试目录：{project / 'tests'}")
        if args.project == "demo" and not (project / "site").is_dir():
            raise ConfigError("project", f"找不到示例站点：{project / 'site'}")
        if config.auth and config.configuration_id:
            _, state = workspace.auth_status(args.project, config.configuration_id)
            if state != "available":
                raise ConfigError("auth_state", f"配置登录态不可用：{state}")
        if args.execution_id:
            report_parent = workspace.reports / args.project / args.mode
            if any(is_link(path) for path in (report_parent.parent, report_parent)):
                raise ConfigError("TP_REPORTS_DIR", "报告路径不允许使用链接")
        run = workspace.create_run_dir(args.project, args.mode, args.execution_id)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    try:
        out = create_report_dir(workspace.reports, args.project, args.mode, topic, datetime.now())
    except OSError:
        parser.error(f"TP_REPORTS_DIR: 无法创建报告目录：{workspace.reports}")
    execution = Execution(args.execution_id, args.project, config, workspace, run, out) if args.execution_id else None
    if args.selection:
        from .regression import ManagedRegression
        execution = ManagedRegression(args, config, workspace, run, out, selection, specs)
    if args.goal_session:
        from .goal import run_goal
        return run_goal(execution, args, config, workspace, goal)
    if execution:
        execution.write_report_identity()
        execution.write()
    print("报告目录", out, flush=True)
    target = ROOT / "checks/explore.py" if args.mode == "explore" else project / "tests"
    if verify:
        target = str(project / args.node.partition("::")[0]) + "::" + args.node.partition("::")[2]
    rootdir = ROOT if args.mode == "explore" else project
    flags = [str(target), "-c", str(ROOT / "pyproject.toml"), "--rootdir", str(rootdir),
             "-p", "playwright", "-p", "testpilot.fixtures",
             "--import-mode=importlib", "-v", "--tb=short", "--tracing=retain-on-failure",
             "--screenshot=only-on-failure", "--output", str(out / "evidence"),
             "--html", str(out / "report.html"), "--self-contained-html",
             "--junitxml", str(out / "results.xml"), "--basetemp", str(run / "tmp"),
             "-o", f"cache_dir={run / 'cache'}"]
    if args.selection:
        flags[:1] = [str(project / item["script"]) + "::" + item["node"].partition("::")[2] for item in specs]
    if config.channel != "chromium":
        flags += ["--browser-channel", config.channel]
    if args.k:
        flags += ["-k", args.k]
    if args.headed:
        flags.append("--headed")
    with run_environment(config, workspace, args.project, out, args.limit):
        if verify:
            checks = ExactChecks([spec])
            result = int(pytest.main(flags, plugins=[checks]))
            item = checks.results.get(args.node)
            if item and (result, item["outcome"]) in ((0, "passed"), (1, "failed")):
                record = record_check(workspace, project, spec, out, item["outcome"])
                print(json.dumps(record, ensure_ascii=False))
            else:
                print("检查未通过独立验证，请核查报告", file=sys.stderr)
                return result or 2
            return result
        if not execution:
            return pytest.main(flags)
        code = int(pytest.main(flags, plugins=[execution.checks] if args.selection else [execution]))
        execution.finish(code)
        if args.mode == "explore" and args.project_id and execution.data["phase"] == "finished":
            workspace.verify_project(args.project, args.project_id)
            pages = json.loads((out / "explore.json").read_text(encoding="utf-8"))["pages"]
            save_candidates(project, args.project_id, args.execution_id, pages)
        return code


if __name__ == "__main__":
    sys.exit(main())
