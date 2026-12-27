import pathlib
import runpy
import subprocess
import unittest
from unittest.mock import patch

worker = runpy.run_path("src/remote/status.py")


class StatusWorkerTests(unittest.TestCase):
    def test_unknown_metrics_and_services_without_systemd(self):
        with (
            patch.object(pathlib.Path, "read_text", side_effect=OSError),
            patch.object(pathlib.Path, "is_dir", return_value=False),
            patch("os.statvfs", side_effect=OSError),
            patch("os.getloadavg", side_effect=OSError),
            patch("subprocess.run") as run,
        ):
            snapshot = worker["snapshot"]()
        self.assertIsNone(snapshot["uptimeSeconds"])
        self.assertIsNone(snapshot["memory"])
        self.assertIsNone(snapshot["disk"])
        self.assertIsNone(snapshot["load"])
        self.assertTrue(all(state is None for state in snapshot["services"].values()))
        run.assert_not_called()

    def test_inactive_is_reported_only_for_a_loaded_service(self):
        for load_state, expected in [("loaded", "inactive"), ("not-found", None), ("masked", None)]:
            with self.subTest(load_state=load_state), patch(
                "subprocess.run",
                return_value=subprocess.CompletedProcess([], 0, f"LoadState={load_state}\nActiveState=inactive\n"),
            ) as run:
                self.assertEqual(worker["service_state"]("ssh"), expected)
                self.assertEqual(run.call_args.args[0], [
                    "systemctl", "show", "--no-pager", "--property=LoadState,ActiveState", "ssh.service"
                ])
                self.assertLess(run.call_args.kwargs["timeout"], 1)
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("systemctl", 0.8)):
            self.assertIsNone(worker["service_state"]("ssh"))
