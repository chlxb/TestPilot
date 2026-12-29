"""Bounded link discovery. Codex chooses additional interactions from these observations."""
from collections import deque
import json
from importlib import import_module
import os
from pathlib import Path
import re
from urllib.parse import urlsplit, unquote

from playwright.sync_api import Error, TimeoutError as PlaywrightTimeout


def origin(url):
    parts = urlsplit(url)
    return parts.scheme, parts.netloc


def display_path(url):
    parts = urlsplit(url)
    # Keep SPA routes, excluding query parameters and ordinary anchors.
    fragment = parts.fragment.split("?", 1)[0].split("#", 1)[0]
    return parts.path + ("#" + fragment if fragment.startswith("/") else "")


def console_error(message, errors):
    if message.type != "error":
        return
    source = urlsplit(message.location.get("url", "")).path
    prefix = f"{source} " if source and "Failed to load resource" in message.text else ""
    errors.append((prefix + message.text)[:300])


def eligible(url, start):
    parts = urlsplit(url)
    return (origin(url) == origin(start) and not parts.query
            and not re.search(r"logout|signout|delete|remove|revoke|reset|download|export|注销|删除|退出",
                              unquote(url), re.I))


def test_explore(entry, context):
    out = Path(os.environ["TP_REPORT"])
    project = os.environ["TP_PROJECT"]
    project_dir = Path(os.environ["TP_PROJECT_DIR"])
    adapter = None
    probe = None
    if (project_dir / "exploration.py").is_file():
        probe = import_module(f"projects.{project}.exploration")
    if (project_dir / "network.py").is_file():
        adapter = import_module(f"projects.{project}.network")
    limit = int(os.environ["TP_LIMIT"])
    queue = deque([entry])
    seen = {entry}
    records = []
    while queue and len(records) < limit:
        url = queue.popleft()
        errors = []
        row = {"path": display_path(url), "issues": errors}
        records.append(row)
        page = context.new_page()
        page.set_default_timeout(10000)
        page.on("pageerror", lambda e: errors.append(str(e)[:300]))
        page.on("console", lambda msg: console_error(msg, errors))
        responses = []
        page.on("response", responses.append)
        page.on("requestfailed", lambda r: errors.append(f"{r.failure} {urlsplit(r.url).path}"))
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            if origin(page.url) != origin(entry):
                errors.append("跳转至其他站点，停止探索")
                continue
            page.wait_for_function("""() => document.body && (document.body.innerText.trim()
                || document.querySelector('input,canvas,img,video'))""")
            page.wait_for_timeout(600)
            try:
                page.wait_for_load_state("networkidle", timeout=4000)
            except PlaywrightTimeout:
                row["note"] = "网络持续活跃，记录仅覆盖采样窗口"
            if origin(page.url) != origin(entry):
                errors.append("页面已跳出探索范围")
                continue
            row["path"] = display_path(page.url)
            row["title"] = page.title()
            row["snapshot"] = page.locator("body").aria_snapshot()[:8000]
            row["image"] = f"page-{len(records)}.png"
            page.screenshot(path=out / row["image"])
            if probe and len(records) == 1:
                row["actions"] = []
                probe.observe(page, row["actions"])
                page.screenshot(path=out / "after.png")
            links = page.locator("a[href]:visible:not([download])").evaluate_all(
                "els => els.map(a => a.href)")
            for link in links:
                if link not in seen and eligible(link, entry):
                    queue.append(link)
                    seen.add(link)
        except (AssertionError, Error) as exc:
            errors.append(str(exc)[:500])
        finally:
            row["network"] = []
            for response in responses.copy():
                is_api = response.request.resource_type in {"xhr", "fetch"}
                if not is_api and response.status < 400:
                    continue
                item = {"path": urlsplit(response.url).path, "status": response.status}
                row["network"].append(item)
                if response.status >= 400:
                    errors.append(f"{response.status} {item['path']}")
                elif (adapter and is_api
                      and "application/json" in response.headers.get("content-type", "")):
                    try:
                        body = response.json()
                        adapter.inspect_json(body, item, errors)
                    except (Error, ValueError):
                        errors.append(f"{item['path']} JSON 读取失败")
            page.close()
            (out / "explore.json").write_text(json.dumps(
                {"pages": records, "pending": len(queue)}, ensure_ascii=False, indent=2
            ), encoding="utf-8")
    (out / "explore.json").write_text(json.dumps(
        {"pages": records, "pending": len(queue), "collection_complete": True}, ensure_ascii=False, indent=2
    ), encoding="utf-8")
    assert not any(r["issues"] for r in records), "发现待核实异常，详见 explore.json"
