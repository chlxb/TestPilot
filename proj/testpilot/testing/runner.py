from datetime import datetime
import json
import sys
from urllib.parse import urlsplit

import pytest

from testpilot.testing.regression.checks import ExactChecks, catalog, check_spec, record_check
from testpilot.testing.execution import Execution, wait_start
from testpilot.testing.exploration.candidates import save_candidates
from testpilot.core.config import ConfigError
from testpilot.reporting.pytest_args import report_arguments
from testpilot.reporting import create_report_dir, report_topic
from testpilot.testing.runtime import run_environment
from testpilot.core.workspace import Workspace, is_link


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


def run(args, config, parser, verify):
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

    if args.mode == "acceptance":
        from .acceptance import validate_selection
        validate_selection(args.k, parser)
    if args.mode == "explore" and args.k:
        parser.error("探索请用 --url 指定入口")
    validate_url(args.project, config.url, parser)
    if args.selection:
        from testpilot.testing.regression.regression import read_selection, resolve_selection
        try:
            selection = read_selection(sys.stdin.buffer, args, config)
        except (ValueError, TypeError, RecursionError):
            parser.error("回归清单无效或身份不匹配")
    if args.goal_session:
        from testpilot.testing.exploration.goal import read_start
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
        from testpilot.testing.regression.regression import ManagedRegression
        execution = ManagedRegression(args, config, workspace, run, out, selection, specs)
    if args.goal_session:
        from testpilot.testing.exploration.goal import run_goal
        return run_goal(execution, args, config, workspace, goal)
    if execution:
        execution.write_report_identity()
        execution.write()
    print("报告目录", out, flush=True)
    target = config.engine_root / "checks/explore.py" if args.mode == "explore" else project / "tests"
    if verify:
        target = str(project / args.node.partition("::")[0]) + "::" + args.node.partition("::")[2]
    rootdir = config.engine_root if args.mode == "explore" else project
    # Keep the plugin id identical to conftest.py and existing external projects.
    flags = [str(target), "-c", str(config.engine_root / "pyproject.toml"), "--rootdir", str(rootdir),
             "-p", "playwright", "-p", "testpilot.fixtures",
             "--import-mode=importlib", "-v", "--tb=short", "--tracing=retain-on-failure",
             *report_arguments(out), "--basetemp", str(run / "tmp"),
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
