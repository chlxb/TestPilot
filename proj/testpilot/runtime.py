"""Compatibility import for testpilot.testing.runtime."""
import sys
from testpilot.testing import runtime as _implementation

sys.modules[__name__] = _implementation
