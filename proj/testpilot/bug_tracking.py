"""Compatibility constructor for existing Feishu scripts."""
from .defects.bug_tracking import Tracker as Workflow, save, read, images, summary
from .integrations.feishu.delivery import FeishuTarget, equivalent


class Tracker(Workflow):
    def __init__(self, ws, project, project_id, alias, mapping, table):
        self.table = table
        super().__init__(ws, project, project_id, alias, mapping, FeishuTarget(table))
