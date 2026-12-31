"""Compatibility import for testpilot.defects.bug_draft."""
import sys
from testpilot.defects import bug_draft as _implementation

sys.modules[__name__] = _implementation
