"""Compatibility import for testpilot.testing.fixtures."""
import sys
from testpilot.testing import fixtures as _implementation

sys.modules[__name__] = _implementation
