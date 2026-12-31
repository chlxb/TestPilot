"""Compatibility import for testpilot.testing.exploration.candidates."""
import sys
from testpilot.testing.exploration import candidates as _implementation

sys.modules[__name__] = _implementation
