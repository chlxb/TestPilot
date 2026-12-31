"""Compatibility import for testpilot.core.config."""
import sys
from testpilot.core import config as _implementation

sys.modules[__name__] = _implementation
