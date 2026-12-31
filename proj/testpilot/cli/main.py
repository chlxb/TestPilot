import json
import sys
from uuid import UUID

from testpilot.core.config import ConfigError, ENGINE_ROOT, load_config
from .arguments import make_parser
from .workspace import auth_command, project_command, project_failure, workspace_command


def main(argv=None, *, engine_root=ENGINE_ROOT):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "feishu":
        if argv[1:2] == ["probe"]:
            from testpilot.cli.feishu_probe import command
        else:
            from testpilot.cli.feishu_cli import command
        return command(argv[1:], engine_root)
    parser = make_parser()
    args = parser.parse_args(argv)
    if args.mode == "feishu":
        parser.error("请使用 feishu probe <项目标识>")
    if args.mode == "workspace" and args.project not in ("init", "check"):
        parser.error("workspace 子命令仅支持 init 和 check")
    if args.mode == "materials":
        from testpilot.requirements.materials import command
        if not args.json or args.execution_id or args.wait_start or args.selection or args.catalog:
            parser.error("请使用 materials put/read <项目标识> --project-id UUID --asset-id UUID --sha256 摘要 --json")
        try:
            return command(args, load_config(vars(args), engine_root=engine_root))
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
        config = load_config(vars(args), engine_root=engine_root)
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

    from testpilot.testing.runner import run

    return run(args, config, parser, verify)
