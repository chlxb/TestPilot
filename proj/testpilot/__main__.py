import argparse
from datetime import datetime
import json
import sys
from urllib.parse import urlsplit

import pytest

from .config import ConfigError, ENGINE_ROOT, load_config
from .reporting import create_report_dir, report_topic
from .runtime import run_environment
from .workspace import ProjectInitError, Workspace


ROOT = ENGINE_ROOT


def make_parser():
    parser = argparse.ArgumentParser(description="TestPilot · Web 测试")
    parser.add_argument("mode", choices=["regression", "explore", "acceptance", "workspace", "project"])
    parser.add_argument("project", help="项目名，或 workspace/project 子命令")
    parser.add_argument("project_code", nargs="?", help="project init 使用的项目标识")
    parser.add_argument("--project-id", help="project init 使用的稳定 UUID")
    parser.add_argument("--workspace", help="工作空间根目录")
    for name in ("projects", "reports", "runs", "local"):
        parser.add_argument(f"--{name}-dir", dest=name, help=f"独立 {name} 目录")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出工作空间或项目初始化结果")
    parser.add_argument("--url")
    parser.add_argument("-k", help="pytest 用例表达式")
    parser.add_argument("--name", help="报告主题，例如 product-search，仅影响目录名")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--channel")
    parser.add_argument("--auth", action=argparse.BooleanOptionalAction, default=None,
                        help="启用或禁用本机登录态")
    parser.add_argument("--limit", type=int, choices=range(1, 31), default=1, metavar="1..30")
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
    if args.mode != "project" and (args.project_code is not None or args.project_id is not None):
        parser.error("项目初始化参数仅用于 project init")
    if args.mode not in ("workspace", "project") and args.json:
        parser.error("--json 仅用于 workspace 或 project")
    try:
        config = load_config(vars(args), engine_root=ROOT)
    except ConfigError as error:
        if args.mode == "project":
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

    if args.mode == "acceptance" and not args.k:
        parser.error("验收请用 -k 指定 Codex 已生成的用例")
    if args.mode == "explore" and args.k:
        parser.error("探索请用 --url 指定入口")
    validate_url(args.project, config.url, parser)
    try:
        topic = report_topic(args.mode, args.k, args.name)
        workspace = Workspace.from_config(config)
        workspace.check()
        project = workspace.project(args.project)
        if args.mode != "explore" and not (project / "tests").is_dir():
            raise ConfigError("project", f"找不到测试目录：{project / 'tests'}")
        if args.project == "demo" and not (project / "site").is_dir():
            raise ConfigError("project", f"找不到示例站点：{project / 'site'}")
        run = workspace.create_run_dir(args.project, args.mode)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    try:
        out = create_report_dir(workspace.reports, args.project, args.mode, topic, datetime.now())
    except OSError:
        parser.error(f"TP_REPORTS_DIR: 无法创建报告目录：{workspace.reports}")
    print("报告目录", out, flush=True)
    target = ROOT / "checks/explore.py" if args.mode == "explore" else project / "tests"
    rootdir = ROOT if args.mode == "explore" else project
    flags = [str(target), "-c", str(ROOT / "pyproject.toml"), "--rootdir", str(rootdir),
             "-p", "playwright", "-p", "testpilot.fixtures",
             "--import-mode=importlib", "-v", "--tb=short", "--tracing=retain-on-failure",
             "--screenshot=only-on-failure", "--output", str(out / "evidence"),
             "--html", str(out / "report.html"), "--self-contained-html",
             "--junitxml", str(out / "results.xml"), "--basetemp", str(run / "tmp"),
             "-o", f"cache_dir={run / 'cache'}"]
    if config.channel != "chromium":
        flags += ["--browser-channel", config.channel]
    if args.k:
        flags += ["-k", args.k]
    if args.headed:
        flags.append("--headed")
    with run_environment(config, workspace, args.project, out, args.limit):
        return pytest.main(flags)


if __name__ == "__main__":
    sys.exit(main())
