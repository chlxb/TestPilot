"""Fixtures shared by external project tests and the engine's explore entry."""

import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from testpilot.core.workspace import configuration_state


@pytest.fixture(scope="session")
def entry():
    if os.getenv("TP_PROJECT") != "demo":
        if not os.getenv("TP_URL"):
            pytest.skip("请通过 python -m testpilot 指定测试环境")
        yield os.environ["TP_URL"]
        return
    folder = Path(os.environ["TP_PROJECT_DIR"]) / "site"
    handler = partial(SimpleHTTPRequestHandler, directory=str(folder))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    local = os.getenv("TP_LOCAL_DIR")
    if local and os.getenv("TP_AUTH") == "1":
        configuration_id = os.getenv("TP_CONFIGURATION_ID")
        if configuration_id:
            state, status = configuration_state(Path(local), os.environ["TP_PROJECT"], configuration_id)
            if status != "available":
                raise ValueError(f"配置登录态不可用：{status}")
            return {**browser_context_args, "storage_state": str(state)}
        state = Path(local) / os.environ["TP_PROJECT"] / "state.json"
        if state.is_file():
            return {**browser_context_args, "storage_state": str(state)}
    return browser_context_args


@pytest.fixture
def observe_value(request):
    """Record non-sensitive business inputs. Only compare explicitly supplied values."""
    observations = []
    request.node.tp_observations = observations

    def observe(label, expected, actual):
        import re
        def safe(value):
            text = str(value)[:240]
            if re.search(r"(?i)token|cookie|password|secret|bearer|authorization|密码|登录态文件内容|://|[/\\].+[/\\]", text):
                return "[已隐藏]"
            return text

        observations.append({"label": safe(label), "expected": safe(expected),
                             "actual": safe(actual), "matched": actual == expected})
        return actual == expected

    return observe
