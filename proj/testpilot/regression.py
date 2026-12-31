"""Compatibility import for testpilot.testing.regression.regression."""
import sys
from testpilot.testing.regression import regression as _implementation

sys.modules[__name__] = _implementation
