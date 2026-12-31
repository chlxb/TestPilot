import json
import sys

from testpilot.core.config import ConfigError
from testpilot.core.workspace import ProjectInitError, Workspace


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
