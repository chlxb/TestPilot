import ast
from pathlib import Path


def violations(source, service):
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [(node.module or "") + "." + a.name for a in node.names]
        else:
            continue
        for name in names:
            if name.split(".")[0] in {"proj", "testpilot"} or (service and "codex" in name.split(".")):
                yield name


def test_backend_layers():
    root = Path(__file__).resolve().parents[1] / "app"
    for path in root.rglob("*.py"):
        assert not list(violations(path.read_text(encoding="utf-8-sig"), "services" in path.parts)), path
    for example in ["from proj import testpilot", "import testpilot.core", "from app.adapters.engine import codex"]:
        assert list(violations(example, True))
    assert not list(violations("from app.adapters.engine import decisions", True))
