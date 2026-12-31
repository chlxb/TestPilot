"""Compatibility import for testpilot.testing.regression.checks."""
import sys
from testpilot.testing.regression import checks as _implementation

sys.modules[__name__] = _implementation
