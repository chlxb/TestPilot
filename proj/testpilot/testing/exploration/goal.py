"""Controlled exploration protocol. Only the parent may authorize a browser."""
import json
import re


def read_start(stream, args, config):
    envelope = json.loads(stream.readline(65536))
    identity = (3, args.execution_id, args.project_id, args.project, config.configuration_id, config.url)
    if tuple(envelope[k] for k in ("version","task","project_id","project","configuration_id","url")) != identity:
        raise ValueError("会话归属错误")
    if not re.fullmatch("[0-9a-f]{64}", envelope["snapshot"]):
        raise ValueError("任务版本缺失")
    if stream.readline(100).strip() != "START " + args.execution_id:
        raise ValueError("许可错误")
    return envelope

from urllib.parse import urlsplit, unquote

from playwright.sync_api import Error as BrowserError


def origin(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
        raise ValueError("入口不可用")
    return parts.scheme, parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)


def safe_text(value, secrets=()):
    text = str(value)
    for secret in secrets:
        if secret:
            text = text.replace(secret, "＊＊＊")
    text = re.sub(r"(?i)(?:https?://|www\.)\S+|\S+@\S+|[\w-]{24,}|[0-9]{7,}", "＊＊＊", text)
    return re.sub(r"(?i)(?:密码|cookie|bearer|账号|token|secret|password|authorization|验证码)\s*[:=： ]\s*\S+",
                  "＊＊＊", text)[:1200]


class Session:
    def __init__(self, context, url, options):
        self.context = context
        self.url = url
        self.options = options
        self.source = origin(url)
        self.handles = {}
        self.secrets = list(options.get("_credentials", {}).values())
        self.generation = 0
        self.alerts = []
        self.page = context.new_page()
        self.page.set_default_timeout(3000)
        self.install_policy()

    def install_policy(self):
        self.context.route("**/*", self.guard)
        self.submit_path = None
        self.context.route_web_socket("**/*", lambda ws: ws.close())
        self.context.on("page", lambda popup: popup.close())

    def guard(self, route):
        request = route.request
        try:
            parts = urlsplit(request.url)
            path = unquote(parts.path)
            safe_method = request.method in ("GET", "HEAD", "OPTIONS") and not re.search(
                r"(?i)delete|remove|revoke|reset|logout|signout|删除|注销|退出", unquote(request.url))
            granted = request.method == "POST" and path == self.submit_path
            if origin(request.url) == self.source and (safe_method or granted):
                if granted:
                    self.submit_path = None
                return route.continue_()
        except ValueError:
            pass
        self.alerts.append("已阻止越界请求或未授权提交")
        route.abort()

    def observe(self):
        page = self.page
        if origin(page.url) != self.source:
            raise ValueError("页面超出范围")
        self.generation += 1
        self.handles.clear()
        controls = []
        for handle in page.query_selector_all("button,a[href],input,select,textarea,[role=button],[role=tab],[role=menuitem],[role=link],summary")[:100]:
            if not handle.is_visible():
                continue
            ref = f"{self.generation}.{len(controls)}"
            label = handle.evaluate("""el => el.getAttribute('aria-label') ||
                el.getAttribute('placeholder') || el.innerText || el.name || el.type || el.tagName""")
            self.handles[ref] = handle
            controls.append({"ref": ref, "label": safe_text(label, self.secrets)})
        parts = urlsplit(page.url)
        route = parts.path + ("#" + parts.fragment.split("?")[0] if parts.fragment.startswith("/") else "")
        body = page.locator("body").inner_text(timeout=1200)
        dialogs = [safe_text(d.inner_text(), self.secrets)
                   for d in page.query_selector_all("dialog[open],[role=dialog],[role=alertdialog]") if d.is_visible()]
        return {"dialogs": dialogs, "identity_available": bool(self.options.get("_credentials")),
                "path": safe_text(unquote(route), self.secrets),
                "text": safe_text(body, self.secrets), "controls": controls,
                "issues": self.alerts[:10], "image": "不可提供（动态页面）"}

    def act(self, event):
        self.alerts.clear()
        self.submit_path = None
        op = event["op"]
        if op == "open":
            self.page.goto(self.url, wait_until="domcontentloaded")
        elif op in ("reload", "back"):
            method = self.page.reload if op == "reload" else self.page.go_back
            method(wait_until="domcontentloaded")
        elif op != "observe":
            handle = self.handles.get(event.get("ref"))
            if not handle or not handle.evaluate("e=>e.isConnected") or not handle.is_visible():
                raise ValueError("控件引用失效")
            self.interact(handle, event)
        self.page.wait_for_timeout(120)
        return self.observe()

    def interact(self, handle, event):
        op = event["op"]
        if op == "click":
            target = handle.evaluate("""e => ({text:e.innerText||e.value||e.ariaLabel||'',
                submit: !!e.form && ['submit','image'].includes(e.type),
                method:e.formMethod || e.form?.method, url:e.href || e.formAction || e.form?.action})""")
            label = target["text"].strip()
            if target["url"] and origin(target["url"]) != self.source:
                raise ValueError("越界")
            if target["submit"] or re.search(r"提交|保存|删除|创建|确认|支付|登录|退出|submit|save|delete|create|logout|sign in", label, re.I):
                path = urlsplit(target["url"] or self.page.url).path
                if not target["submit"] or (target["method"] or "").lower() != "post":
                    raise ValueError("未知提交范围")
                if not self.authorized(label, path):
                    raise ValueError("未授权")
                self.submit_path = path
            handle.click()
        elif op in ("fill","credential"):
            kind = handle.evaluate("el=>el.type")
            if kind not in ("text","email","search","tel","password","number","textarea"):
                raise ValueError("受限输入")
            if op == "credential":
                field = event.get("field")
                value = self.options.get("_credentials", {}).get(field)
                if not value or (field == "password") != (kind == "password"):
                    raise ValueError("本机身份不可用")
            else:
                value = event["value"]
                if kind == "password" or not isinstance(value, str) or len(value)>120 or safe_text(value) != value:
                    raise ValueError("敏感输入已阻止")
            handle.fill(value)
        elif op == "select":
            handle.select_option(event["value"])
        else:
            raise ValueError("动作不支持")

    def authorized(self, label, path):
        if label in self.options.get("auth_actions", []) and re.fullmatch(
                r"登录|登出|退出登录|退出|login|log in|sign in|logout|sign out", label, re.I):
            return True
        grant = self.options.get("grant")
        return bool(grant and grant["label"] == label and grant["path"] == path
                    and grant["object"] in unquote(path).split("/"))

from testpilot.core.workspace import configuration_state, is_link


def local_identity(workspace, args, config, options):
    path = None
    if config.auth:
        path, status = configuration_state(workspace.local, args.project, config.configuration_id)
        if status != "available":
            raise ValueError("登录态不可用")
    alias = options.get("identity")
    if alias:
        if not re.fullmatch("[A-Za-z0-9_-]{1,40}", alias):
            raise ValueError("身份引用无效")
        folder = workspace.local / args.project / config.configuration_id
        source = folder / (alias + ".credentials.json")
        if any(is_link(p) for p in (folder.parent, folder, source)) or not source.resolve().is_relative_to(workspace.local.resolve()):
            raise ValueError("身份引用越界")
        if source.is_file() and source.stat().st_size <= 4096:
            values = json.loads(source.read_text("utf-8"))
            if set(values) == {"username","password"} and all(isinstance(v,str) and v for v in values.values()):
                options["_credentials"] = values
    return str(path) if path else None

import time


class SessionProgress:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.start = clock()
        self.used = 0
        self.last = None

    def apply(self, seq, command, session):
        if self.last and self.last[0] == seq:
            if command != self.last[1]:
                raise ValueError("步骤冲突")
            return self.last[2]
        if seq != (self.last[0] + 1 if self.last else 0):
            raise ValueError("序号错误")
        if command["op"] != "observe":
            self.used += 1
        session.page.set_default_timeout(3500)
        try:
            observation = session.act(command)
        except (BrowserError, ValueError, KeyError, TypeError):
            observation = {"blocked":"操作受阻，请核对范围、控件和前置条件"}
        reply = {"seq":seq, "observation":observation, "used":self.used,
                 "elapsed":round(self.clock()-self.start, 2), "stop":None}
        self.last = (seq, command, reply)
        return reply

import hashlib
import os
import queue
import sys
import tempfile
from threading import Thread
from playwright.sync_api import sync_playwright


def publish(path, value):
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)
    return hashlib.sha256(payload).hexdigest()


def clean(obj, secrets):
    if isinstance(obj, list):
        return [clean(v, secrets) for v in obj]
    if isinstance(obj, dict):
        return {key:clean(v, secrets) for key,v in obj.items()}
    return safe_text(obj, secrets) if isinstance(obj,str) else obj


class Evidence:
    def __init__(self, execution, options):
        self.execution = execution
        self.root = execution.report
        self.data = execution.data
        self.options = options
        self.data.update(version=3, mode="goal_explore", snapshot=options["snapshot"],
                         evidence={}, operations=0, elapsed=0, pages=0, issue_count=0)
        execution.write_report_identity()
        execution.write()

    def record(self, response, action):
        seq = response["seq"]
        item = dict(response, action={k:v for k,v in action.items() if k in ("op","ref")})
        self.data["evidence"][str(seq)] = publish(self.root / f"step-{seq}.json",item)
        observation = response["observation"]
        self.data["pages"] += int("path" in observation)
        self.data["issue_count"] += len(observation.get("issues",[]))
        self.data.update(operations=response["used"], elapsed=response["elapsed"])
        self.execution.write()

    def seal(self, scenarios, reason, progress):
        covered = {item["target"] for item in scenarios}
        for target in self.options.get("targets", [0]):
            if target not in covered:
                scenarios.append({"id":f"missing:{target}","title":"目标第"+str(target+1)+"行","target":target})
        for scenario in scenarios:
            if not scenario.get("outcome"):
                scenario.update(outcome="uncovered",reason="尚未完成")
        counts = {k:sum(s["outcome"]==k for s in scenarios)
                  for k in ("matched","mismatch","pending","blocked","uncovered")}
        data = self.data
        data.update(stop=reason, elapsed=round(progress.clock()-progress.start,2), counts=counts)
        data["issue_count"] += counts["mismatch"]
        data["digest"] = publish(self.root/"goal.json", {"task":data["execution_id"],
            "snapshot":data["snapshot"], "scenarios":scenarios, "stop":reason, "counts":counts})
        from testpilot.testing.exploration.candidates import save_candidates
        from pathlib import Path
        if "project_dir" in self.options:
            entry = urlsplit(self.options["url"])
            where = entry.path + ("#"+entry.fragment.split("?")[0] if entry.fragment.startswith("/") else "")
            data["case_digest"] = save_candidates(Path(self.options["project_dir"]), self.options["project_id"],data["execution_id"],[],
                            scenarios=scenarios,entry=safe_text(where or "/", self.options.get("_credentials",{}).values()))
        lines = ["# 目标探索", data["execution_id"], "停止原因 " + reason]
        for item in scenarios:
            lines.append(f'- {item["title"]} · {item["outcome"]} · {item.get("reason","")}')
        (self.root/"summary.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
        data.update(phase="finished", exit_code=0,
                    result="findings" if data["issue_count"] or counts["mismatch"] else "no_findings")
        self.execution.write()


def read_commands(commands):
    try:
        while line := sys.stdin.readline(262144):
            message = json.loads(line)
            commands.put(message)
            if message["command"]["op"] == "finish":
                return
    except (ValueError, AttributeError):
        pass
    commands.put(None)


def drive(session, evidence, progress, commands):
    scenarios = []
    seq = 0
    action = {"op":"open"}
    while True:
        if action is None:
            return 2
        if action.get("op") == "finish":
            evidence.seal(scenarios, "finished", progress)
            return 0
        if action.get("op") == "sync":
            scenarios = clean(action["scenarios"], session.secrets)
            response = dict(seq=seq, used=progress.used, elapsed=round(progress.clock()-progress.start,2),
                            observation={"accepted":True},stop=None)
            progress.last = (seq, action, response)
        else:
            response = progress.apply(seq, action, session)
        evidence.record(response, action)
        message = commands.get()
        if message is None:
            return 2
        if message["seq"] == seq and message["command"] == action:
            continue
        if message["seq"] != seq+1 or message["version"] != 3:
            raise ValueError("序号错误")
        seq += 1
        action = message["command"]


def run_goal(execution, args, config, workspace, goal):
    progress = SessionProgress()
    workspace.verify_project(args.project,args.project_id)
    goal["project_dir"] = workspace.project(args.project)
    evidence = Evidence(execution,goal)
    commands = queue.Queue(maxsize=4)
    Thread(target=read_commands, args=(commands,), daemon=True).start()
    try:
        storage = local_identity(workspace,args,config,goal)
        with sync_playwright() as driver:
            browser = driver.chromium.launch(channel=config.channel, headless=not args.headed)
            try:
                context = browser.new_context(storage_state=storage,service_workers="block",accept_downloads=False)
                session = Session(context,config.url,goal)
                code = drive(session,evidence,progress,commands)
            finally:
                browser.close()
        return code
    except (BrowserError, ValueError, KeyError, TypeError, OSError):
        execution.data.update(phase="failed", error_code="goal_failed", exit_code=2, result="unavailable")
        execution.write()
        return 2
