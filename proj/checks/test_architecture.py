import ast
from importlib.util import resolve_name
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "testpilot"
ALLOWED = {
    "core": set(),
    "requirements": {"core"},
    "reporting": {"core"},
    "testing": {"core", "requirements", "reporting"},
    "defects": {"core"},
    "integrations": {"core", "defects"},
    "project_adapters": {"core", "integrations"},
    "cli": {"core", "requirements", "reporting", "testing", "defects", "integrations", "project_adapters"},
}
COMPAT = set("bitable bug_draft bug_tracking candidates checks config execution feishu feishu_cli feishu_http feishu_probe fixtures goal materials regression runtime table_mapping workspace".split())


def imports(source, package):
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            yield from (item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            yield from (base + "." + item.name for item in node.names)


def invalid(source, package):
    domain = package.split(".")[1] if "." in package else None
    for name in imports(source, package):
        parts = name.split(".")
        if parts[0] in {"backend", "app", "frontend", "proj"}:
            yield name
        if parts[0] == "testpilot" and domain and len(parts) > 1:
            if parts[1] != domain and parts[1] not in ALLOWED[domain]:
                yield name
            elif parts[1:3] == ["project_adapters", "ifec"] and domain != "project_adapters":
                yield name


def test_layers():
    for file in ROOT.rglob("*.py"):
        package = ".".join(file.relative_to(ROOT.parent).parent.parts)
        if file.parent == ROOT:
            assert file.stem in COMPAT | {"__main__", "__init__"}
        assert not list(invalid(file.read_text(encoding="utf8"), package)), file


def test_import_examples():
    for code in ["import app.main", "from .. import config", "from testpilot import testing",
                 "import testpilot.project_adapters.ifec", "from ..integrations import feishu"]:
        assert list(invalid(code, "testpilot.defects"))
    assert not list(invalid("from ..core import config", "testpilot.defects"))
