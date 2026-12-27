"""Exercise the real source worker with a private project and a simulated Docker CLI."""
import hashlib
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from test_remote import scope


class SourceFailureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = pathlib.Path(temp.name)
        self.root = base / "worker"
        self.app = base / "app"
        self.app.mkdir()
        (self.app / "state").write_text("only synthetic state")
        self.ids = ["initially-running-1", "initially-running-2"]
        self.ident = "00000000-0000-4000-8000-000000000022"
        self.payload = {"backupId": self.ident, "paths": [str(self.app)], "healthChecks": []}
        self.archive = self.root / (self.ident + ".tar")
        projects = [{"index": 0, "name": "sample", "sourcePath": str(self.app), "containers": [], "imagePins": {}, "config": {}}]
        state = ({"machineId": "fixture"}, projects, [], self.ids, [])
        patch = mock.patch.dict(scope, ROOT=self.root, resolve_projects=lambda paths: state, run=self.docker)
        patch.start()
        self.addCleanup(patch.stop)
        self.commands = []
        self.failure = None

    def docker(self, args, **kwargs):
        self.commands.append(args)
        self.assertFalse(self.archive.exists())
        marker = self.root / "source-restart.json"
        self.assertEqual(json.loads(marker.read_text())["containers"], self.ids)
        if self.failure:
            self.failure(args)

    def test_hash_and_permissions_of_complete_archive(self):
        summary = scope["prepare_snapshot"](self.payload)
        self.assertEqual(hashlib.sha256(self.archive.read_bytes()).hexdigest(), summary["sha256"])
        self.assertEqual(self.archive.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.archive.stat().st_size, summary["bytes"])
        self.assertFalse((self.root / "source-restart.json").exists())

    def test_partial_stop_attempts_restart(self):
        def interrupt(args):
            if args[1] == "stop":
                raise RuntimeError("interrupted stop")
        self.failure = interrupt
        with self.assertRaisesRegex(RuntimeError, "interrupted stop"):
            scope["prepare_snapshot"](self.payload)
        self.assertEqual(self.commands[-1], ["docker", "start", *self.ids])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_restart_failure_keeps_marker_and_blocks_retry(self):
        def fail(args):
            if args[1] == "start" and self.ids[0] in args:
                raise RuntimeError("temporarily unavailable")
        self.failure = fail
        with self.assertRaisesRegex(RuntimeError, "restart incomplete"):
            scope["prepare_snapshot"](self.payload)
        self.assertEqual(self.commands[-2:], [["docker", "start", item] for item in self.ids])
        self.assertFalse(self.archive.exists())
        with self.assertRaisesRegex(RuntimeError, "interrupted snapshot"):
            scope["prepare_snapshot"](self.payload)
        self.assertEqual([p.name for p in self.root.iterdir()], ["source-restart.json"])

    def test_oversized_snapshot_removed_and_source_restarted(self):
        with mock.patch.dict(scope, MAX_ARCHIVE=1024):
            with self.assertRaisesRegex(RuntimeError, "size limit"):
                scope["prepare_snapshot"](self.payload)
        self.assertEqual(self.commands[-1], ["docker", "start", *self.ids])
        self.assertEqual(list(self.root.iterdir()), [])
