"""Compatibility import for testpilot.testing.exploration.goal."""
import sys
from testpilot.testing.exploration import goal as _implementation

sys.modules[__name__] = _implementation
