"""Compatibility import for testpilot.integrations.feishu.feishu."""
import sys
from testpilot.integrations.feishu import feishu as _implementation

from .project_adapters.feishu_config import settings

_implementation.settings = settings
sys.modules[__name__] = _implementation
