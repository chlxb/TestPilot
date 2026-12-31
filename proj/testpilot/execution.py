"""Compatibility import for testpilot.testing.execution."""
import sys
from testpilot.testing import execution as _implementation

sys.modules[__name__] = _implementation
