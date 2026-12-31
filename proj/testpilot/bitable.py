"""Compatibility import for testpilot.integrations.feishu.bitable."""
import sys
from testpilot.integrations.feishu import bitable as _implementation

sys.modules[__name__] = _implementation
