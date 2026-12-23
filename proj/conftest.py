import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def entry():
    if os.getenv("TP_PROJECT") != "demo":
        if not os.getenv("TP_URL"):
            pytest.skip("请通过 python -m testpilot 指定测试环境")
        yield os.environ["TP_URL"]
        return
    folder = Path(__file__).parent / "projects/demo/site"
    handler = partial(SimpleHTTPRequestHandler, directory=str(folder))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    state = Path(".local") / os.getenv("TP_PROJECT", "default") / "state.json"
    if state.is_file() and os.getenv("TP_AUTH") == "1":
        return {**browser_context_args, "storage_state": str(state)}
    return browser_context_args
