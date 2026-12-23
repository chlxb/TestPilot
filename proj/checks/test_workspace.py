from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from testpilot.config import ConfigError, load_config
from testpilot.workspace import Workspace


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / "引擎 根"
        self.root.mkdir()

    def workspace(self, **options):
        return Workspace.from_config(load_config(options, engine_root=self.root, environ={}))

    def test_defaults_and_independent_paths(self):
        workspace = self.workspace()
        self.assertEqual(workspace.workspace, self.root.parent / "workspace")
        self.assertEqual(workspace.local, workspace.workspace / ".local")
        for name in ("projects", "reports", "runs", "local"):
            with self.subTest(name=name):
                workspace = self.workspace(workspace="../新 空间", **{name: "../资产 目录"})
                self.assertEqual(getattr(workspace, name), self.root.parent / "资产 目录")
                for other in ({"projects", "reports", "runs", "local"} - {name}):
                    self.assertEqual(getattr(workspace, other).parent, workspace.workspace)
        other = self.root.parent / "另一个 projects"
        workspace = self.workspace(projects=str(other))
        self.assertEqual(workspace.projects, other)
        with patch("os.getcwd", return_value=str(self.root.parent)):
            self.assertEqual(self.workspace(projects=str(other)), workspace)

    def test_init_and_existing_file(self):
        workspace = self.workspace(projects="../测试 项目", reports="../报告 目录")
        with self.assertRaisesRegex(ConfigError, "workspace init"):
            workspace.check()
        workspace.init()
        workspace.check()
        (workspace.projects / "demo").mkdir()
        marker = workspace.projects / "demo" / "original"
        marker.write_text("saved", encoding="utf-8")
        workspace.init()
        self.assertEqual(marker.read_text(encoding="utf-8"), "saved")
        self.assertEqual(workspace.project("demo"), marker.parent)
        for name in ("../demo", "Demo", "missing"):
            with self.assertRaises(ConfigError):
                workspace.project(name)

    def test_reject_conflict_and_file(self):
        workspace = self.workspace(projects="../same", reports="../same")
        with self.assertRaisesRegex(ConfigError, "TP_REPORTS_DIR"):
            workspace.init()
        self.assertFalse(workspace.projects.exists())
        workspace = self.workspace(reports="../occupied")
        workspace.reports.touch()
        with self.assertRaisesRegex(ConfigError, "TP_REPORTS_DIR"):
            workspace.init()
        self.assertTrue(workspace.reports.is_file())

    def test_write_error(self):
        workspace = self.workspace()
        workspace.init()
        with patch("testpilot.workspace.tempfile.NamedTemporaryFile", side_effect=PermissionError):
            with self.assertRaisesRegex(ConfigError, "TP_PROJECTS_DIR"):
                workspace.check()

    def test_concurrent_runs(self):
        workspace = self.workspace()
        workspace.init()
        with ThreadPoolExecutor(max_workers=4) as pool:
            paths = list(pool.map(lambda _: workspace.create_run_dir("demo", "explore"), range(8)))
        self.assertEqual(len(set(paths)), len(paths))
        for path in paths:
            self.assertEqual(path.parent, workspace.runs / "demo/explore")
