"""Compatibility import for testpilot.integrations.feishu.table_mapping."""
import sys
from testpilot.integrations.feishu import table_mapping as _implementation

sys.modules[__name__] = _implementation
