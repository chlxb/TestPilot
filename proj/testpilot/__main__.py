import argparse
from datetime import datetime
from pathlib import Path
import os
import re
import sys
from urllib.parse import urlsplit

import pytest

from .reporting import create_report_dir, report_topic

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description="TestPilot · Web 测试")
    parser.add_argument("mode", choices=["regression", "explore", "acceptance"])
    parser.add_argument("project")
    parser.add_argument("--url", default=os.getenv("TP_URL"))
    parser.add_argument("-k", help="pytest 用例表达式")
    parser.add_argument("--name", help="报告主题，例如 product-search，仅影响目录名")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--channel", default=os.getenv("TP_CHANNEL", "msedge" if os.name == "nt" else "chromium"))
    parser.add_argument("--limit", type=int, choices=range(1, 31), default=1, metavar="1..30")
    args = parser.parse_args()
    os.chdir(ROOT)
    if not re.fullmatch(r"[a-z][a-z0-9_]*", args.project):
        parser.error("项目名仅支持小写字母、数字和下划线")
    project = Path("projects") / args.project
    if not project.is_dir():
        parser.error("找不到项目目录")
    if args.mode == "acceptance" and not args.k:
        parser.error("验收请用 -k 指定 Codex 已生成的用例")
    if args.mode == "explore" and args.k:
        parser.error("探索请用 --url 指定入口")
    if args.project != "demo":
        url = urlsplit(args.url or "")
        if url.scheme not in ("http", "https") or not url.hostname or url.username is not None:
            parser.error("请使用 --url 指定测试入口，不要包含账号密码")
    elif args.url:
        parser.error("demo 仅运行内置示例，请取消 URL 设置")
    try:
        topic = report_topic(args.mode, args.k, args.name)
    except ValueError as error:
        parser.error(str(error))
    out = create_report_dir(ROOT / "reports", args.project, args.mode, topic, datetime.now())
    print("报告目录", out, flush=True)
    os.environ.update(TP_REPORT=str(out), TP_LIMIT=str(args.limit), TP_PROJECT=args.project,
                      TP_URL=args.url or "")
    target = "checks/explore.py" if args.mode == "explore" else str(project / "tests")
    flags = [target, "-v", "--tb=short", "--tracing=retain-on-failure",
             "--screenshot=only-on-failure", "--output", str(out / "evidence"),
             "--html", str(out / "report.html"), "--self-contained-html",
             "--junitxml", str(out / "results.xml")]
    if args.channel != "chromium":
        flags += ["--browser-channel", args.channel]
    if args.k:
        flags += ["-k", args.k]
    if args.headed:
        flags.append("--headed")
    return pytest.main(flags)


if __name__ == "__main__":
    sys.exit(main())
