"""Compatibility import for testpilot.cli.feishu_cli."""
import sys
from testpilot.cli import feishu_cli as _implementation

sys.modules[__name__] = _implementation
