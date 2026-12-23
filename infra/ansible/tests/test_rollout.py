import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "files"))
import movement_rollout as deploy


class Rollout(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name).resolve()
        self.conf = root / "nginx.conf"
        self.conf.write_text("# green\nprevious")
        self.old = root / "green"
        self.old.mkdir()
        (self.old / "REVISION").write_text("old")
        for port in deploy.PORTS:
            (root / str(port)).symlink_to(self.old)
        self.new = root / "release-new"
        self.new.mkdir()
        self.enterContext(patch.multiple(deploy, ROOT=root, CONF=self.conf))
        self.enterContext(patch.object(deploy, "listening", return_value=True))
        self.enterContext(patch.object(deploy, "mode_is", return_value=False))
        self.enterContext(patch.object(deploy, "validate"))
        self.enterContext(patch.object(deploy, "stage", return_value=self.new))
        self.run_command = self.enterContext(patch.object(deploy, "run", return_value="inactive"))
        self.verify = self.enterContext(patch.object(deploy, "verify"))
        self.withdraw = self.enterContext(patch.object(deploy, "withdraw"))
        self.reload = self.enterContext(patch.object(deploy, "reload_proxy"))

    def switch(self):
        deploy.rollout("127.0.0.1", "new", None, 10, False, ("127.0.0.2", 14031))

    def test_never_starts_a_second_pool(self):
        self.switch()
        self.withdraw.assert_called_once_with(
            "127.0.0.1", deploy.PORTS, 10, ("127.0.0.2", 14031))
        changes = [c for c in self.run_command.call_args_list if c.args[1] in ("disable", "enable")]
        self.assertEqual(changes, [
            call("systemctl", "disable", "--now", *deploy.units()),
            call("systemctl", "enable", "--now", *deploy.units()),
        ])
        self.verify.assert_called_with(deploy.PORTS, "new")
        self.assertTrue(all((self.root / str(p)).resolve() == self.new for p in deploy.PORTS))

    def test_drain_timeout_restores_admission_without_stopping_workers(self):
        self.withdraw.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.switch()
        self.assertFalse(any(c.args[1] == "disable" for c in self.run_command.call_args_list))
        self.reload.assert_called_once_with(self.conf.read_text(), "local")
        self.verify.assert_called_with(deploy.PORTS, "old")

    def test_unready_release_restarts_previous_snapshot(self):
        self.verify.side_effect = [None, TimeoutError, None, None]
        with self.assertRaises(TimeoutError):
            self.switch()
        self.assertTrue(all((self.root / str(p)).resolve() == self.old for p in deploy.PORTS))
        self.verify.assert_called_with(deploy.PORTS, "old")
        self.reload.assert_called_once_with(self.conf.read_text(), "local")

    def test_same_revision_does_not_drain(self):
        self.conf.write_text("# rolling\n" + deploy.render(deploy.PORTS, "127.0.0.1"))
        (self.old / "REVISION").write_text("new")
        with patch.object(deploy, "mode_is", return_value=True):
            self.switch()
        self.withdraw.assert_not_called()

    def test_failed_reload_rolls_back(self):
        self.reload.side_effect = [RuntimeError, None]
        with self.assertRaises(RuntimeError):
            self.switch()
        self.verify.assert_called_with(deploy.PORTS, "old")
        self.reload.assert_called_with(self.conf.read_text(), "local")

    def test_first_install_waits_for_idle(self):
        self.conf.unlink()
        with patch.object(deploy, "idle", return_value=False), self.assertRaises(RuntimeError):
            self.switch()
        self.assertFalse(self.conf.exists())
        self.run_command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
