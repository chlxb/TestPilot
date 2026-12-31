"""Compatibility import for testpilot.cli.feishu_probe."""
import sys
from testpilot.cli import feishu_probe as _implementation

sys.modules[__name__] = _implementation
