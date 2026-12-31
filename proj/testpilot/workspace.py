"""Compatibility import for testpilot.core.workspace."""
import sys
from testpilot.core import workspace as _implementation

sys.modules[__name__] = _implementation
