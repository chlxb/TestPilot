"""Compatibility import for testpilot.integrations.feishu.feishu_http."""
import sys
from testpilot.integrations.feishu import feishu_http as _implementation

sys.modules[__name__] = _implementation
