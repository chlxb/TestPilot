from pathlib import Path
import unittest
from tempfile import TemporaryDirectory

from testpilot.config import ConfigError, load_config


class ConfigTests(unittest.TestCase):
    def test_precedence(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env").write_text('TP_WORKSPACE="中文 路径"\nTP_URL=http://example.test\nTP_CHANNEL=edge\nTP_AUTH=1\nSCRIPT_VALUE=file', encoding="utf-8")
            cli = {"workspace": "cli", "url": "", "channel": "chromium", "auth": False}
            env = {"TP_WORKSPACE": "process", "TP_CHANNEL": "chrome", "SCRIPT_VALUE": "process"}
            config = load_config(cli, engine_root=root, environ=env)
            self.assertEqual(config.paths["workspace"], "cli")
            self.assertEqual(config.url, "")
            self.assertEqual(config.channel, "chromium")
            self.assertFalse(config.auth)
            self.assertEqual(config.environment["SCRIPT_VALUE"], "process")
            self.assertEqual(load_config({}, engine_root=root, environ=env).paths["workspace"], "process")
            self.assertEqual(load_config({}, engine_root=root, environ={}).paths["workspace"], "中文 路径")
            self.assertTrue(load_config({}, engine_root=root, environ={}).auth)
            (root / ".env").unlink()
            self.assertEqual(load_config({}, engine_root=root, environ={}).paths["workspace"], "../workspace")

    def test_explicit_env_and_literal_path(self):
        with TemporaryDirectory() as folder:
            parent = Path(folder)
            root = parent / "proj"
            root.mkdir()
            (parent / ".env").write_text("TP_WORKSPACE=wrong", encoding="utf-8")
            (root / ".env").write_text("TP_PROJECTS_DIR='D:\\测试 文件\\new' # path\n", encoding="utf-8")
            config = load_config({}, engine_root=root, environ={})
            self.assertEqual(config.paths["workspace"], "../workspace")
            self.assertEqual(config.paths["projects"], r"D:\测试 文件\new")

    def test_errors_do_not_disclose_values(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ConfigError, "TP_AUTH") as error:
                load_config({}, engine_root=root, environ={"TP_AUTH": "secret"})
            self.assertNotIn("secret", str(error.exception))
            with self.assertRaisesRegex(ConfigError, "TP_WORKSPACE"):
                load_config({"workspace": ""}, engine_root=root, environ={})
            (root / ".env").write_text('TOKEN="secret', encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, ".env 第 1 行") as error:
                load_config({}, engine_root=root, environ={})
            self.assertNotIn("secret", str(error.exception))

    def test_configuration_id(self):
        from uuid import uuid4
        with TemporaryDirectory() as folder:
            root = Path(folder)
            a, b, c = (str(uuid4()) for _ in range(3))
            self.assertIsNone(load_config({}, engine_root=root, environ={}).configuration_id)
            (root / ".env").write_text(f"TP_CONFIGURATION_ID={a}", encoding="utf-8")
            env = {"TP_CONFIGURATION_ID": b}
            self.assertEqual(load_config({}, engine_root=root, environ={}).configuration_id, a)
            self.assertEqual(load_config({}, engine_root=root, environ=env).configuration_id, b)
            self.assertEqual(load_config({"configuration_id": c.upper()}, engine_root=root, environ=env).configuration_id, c)
            with self.assertRaisesRegex(ConfigError, "TP_CONFIGURATION_ID"):
                load_config({"configuration_id": "../secret"}, engine_root=root, environ=env)
