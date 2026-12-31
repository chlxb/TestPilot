"""Entry point for Feishu operations."""
import argparse
import json
import sys
from pathlib import Path
from testpilot.defects.bug_draft import draft

from testpilot.integrations.feishu.bitable import Table
from testpilot.core.config import ConfigError, load_config
from testpilot.integrations.feishu.feishu import ProbeError
from testpilot.project_adapters.feishu_config import settings
from .identity import owner
from testpilot.integrations.feishu.delivery import FeishuTarget
from testpilot.core.workspace import Workspace
from testpilot.integrations.feishu.table_mapping import approval, check, identity, select


def command(argv, root):
    parser = argparse.ArgumentParser(prog="python -m testpilot feishu", allow_abbrev=False)
    parser.add_argument("operation", choices=["schema", "mapping", "bug"])
    if argv[:1] == ["bug"]:
        parser.add_argument("action", choices=["draft", "preview", "submit", "show", "link", "retest"])
        parser.add_argument("--draft", type=Path)
        parser.add_argument("--confirm")
        parser.add_argument("--resume", action="store_true")
        parser.add_argument("--id")
    if argv[:1] == ["mapping"]:
        parser.add_argument("action", choices=["check"])
        parser.add_argument("--approve")
    parser.add_argument("--alias")
    parser.add_argument("project")
    parser.add_argument("--tables", action="store_true")
    args = parser.parse_args(argv)
    try:
        config = load_config({}, engine_root=root)
        ws = Workspace.from_config(config)
        ws.check()
        project_id = owner(ws, args.project)
        if args.operation == "bug" and args.action == "draft":
            if not args.draft:
                parser.error("需要 --draft")
            output = draft(ws, args.project, json.loads(args.draft.read_text(encoding="utf-8-sig")))
        elif args.operation == "schema":
            table = Table(settings(config, args.project, args.alias))
            output = table.list_tables() if args.tables else {
                **identity(project_id, table), "fields": table.schema()}
        else:
            alias, mapping = select(ws.project(args.project), args.alias, project_id)
            table = Table(settings(config, args.project, alias))
            if args.operation == "mapping":
                bound = check(mapping, identity(project_id, table), table.schema())
                output = {"alias": alias, "fields": bound, "rules": mapping["fields"],
                          **approval(ws.local, alias, mapping, bound, args.approve)}
            else:
                from testpilot.defects.bug_tracking import Tracker
                tracker = Tracker(ws, args.project, project_id, alias, mapping, FeishuTarget(table))
                if args.action == "preview" and args.draft:
                    output = tracker.preview(json.loads(args.draft.read_text(encoding="utf-8-sig")))
                elif args.action == "submit" and args.confirm:
                    output = tracker.submit(args.confirm, args.resume)
                elif args.action == "show" and args.id:
                    output = tracker.show(args.id)
                elif args.action == "link" and args.confirm and args.id:
                    output = tracker.link(args.confirm, args.id)
                elif args.action == "link" and args.draft:
                    output = tracker.candidates(json.loads(args.draft.read_text(encoding="utf-8-sig")))
                elif args.action == "retest" and args.id and args.draft:
                    output = tracker.retest(args.id, json.loads(args.draft.read_text(encoding="utf-8-sig")))
                elif args.action == "retest" and args.confirm:
                    output = tracker.confirm_retest(args.confirm)
                else:
                    parser.error("缺少操作参数")
        print(json.dumps(output, ensure_ascii=False, indent=2))
    except (ProbeError, ConfigError) as error:
        print(error, file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print("本地文件或飞书响应格式异常", file=sys.stderr)
        return 1
    return 0
