import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "files"))
import movement_rollout as deploy


class Rollout(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.conf = root / "nginx.conf"
        self.conf.write_text("# blue\noriginal")
        self.enterContext(patch.multiple(deploy, ROOT=root, CONF=self.conf))
        self.enterContext(patch.object(deploy, "revision", return_value="old"))
        self.run_command = self.enterContext(patch.object(deploy, "run"))
        self.verify = self.enterContext(patch.object(deploy, "verify"))
        self.prepare = self.enterContext(patch.object(deploy, "prepare"))
        self.retire = self.enterContext(patch.object(deploy, "retire"))

    def switch(self):
        deploy.rollout("127.0.0.1", "new", None, 10, False)

    def test_unready_pool_never_receives_traffic(self):
        self.prepare.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.switch()
        self.assertEqual(self.conf.read_text(), "# blue\noriginal")
        self.run_command.assert_any_call("systemctl", "disable", "--now", *deploy.units("green"))

    def test_switch_failure_restores_previous_config(self):
        self.verify.side_effect = [None, TimeoutError, None]
        with self.assertRaises(TimeoutError):
            self.switch()
        self.assertEqual(self.conf.read_text(), "# blue\noriginal")
        self.verify.assert_called_with("blue", "old")
        self.retire.assert_called_with("green", 10)

    def test_drain_timeout_keeps_new_routes(self):
        self.retire.side_effect = [None, TimeoutError]
        with self.assertRaises(TimeoutError):
            self.switch()
        self.assertTrue(self.conf.read_text().startswith("# green\n"))
        self.retire.assert_called_with("blue", 10)

    def test_first_install_waits_for_idle(self):
        self.conf.unlink()
        with patch.object(deploy, "idle", return_value=False), self.assertRaises(RuntimeError):
            self.switch()
        self.assertFalse(self.conf.exists())
        self.run_command.assert_any_call("systemctl", "enable", "--now", deploy.LEGACY)


if __name__ == "__main__":
    unittest.main()
