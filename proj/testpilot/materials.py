"""Compatibility import for testpilot.requirements.materials."""
import sys
from testpilot.requirements import materials as _implementation

sys.modules[__name__] = _implementation
