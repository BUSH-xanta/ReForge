import os
import pathlib
import runpy
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

change = runpy.run_path("src/remote/authorized-key.py")["change"]
LINE = ("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFOV0obo+mKpUX0tPrEDDyPQXAPythIzDbWmElGJp0uo "
        "reforge-01234567-0123-0123-0123-0123456789ab")


class AuthorizedKeyTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        home = pathlib.Path(folder)
        self.enterContext(patch.object(pathlib.Path, "home", return_value=home))
        self.keys = home / ".ssh" / "authorized_keys"
        self.keys.parent.mkdir(mode=0o700)
        self.original = b"# an existing file without a final newline"
        self.keys.write_bytes(self.original)
        self.keys.chmod(0o600)

    def test_append_and_duplicate_preserve_contents_and_inode(self):
        for initial in (b"", self.original + b"\n", self.original):
            with self.subTest(initial=initial):
                self.keys.write_bytes(initial)
                inode = self.keys.stat().st_ino
                self.assertEqual(change({"action": "add", "line": LINE}), {"added": 1})
                self.assertEqual(change({"action": "add", "line": LINE}), {"added": 0})
                self.assertEqual(self.keys.read_bytes(), initial + b"\n" + LINE.encode() + b"\n")
                self.assertEqual(self.keys.stat().st_ino, inode)

    @unittest.skipUnless(shutil.which("ssh-keygen"), "requires OpenSSH ssh-keygen")
    def test_independent_append_without_newline_preserves_three_usable_keys(self):
        def fingerprints(path):
            output = subprocess.check_output(["ssh-keygen", "-lf", str(path)], text=True)
            return [line.split()[1] for line in output.splitlines()]

        public_keys = []
        expected = []
        for name in ("original", "independent", "managed"):
            key = self.keys.parent / name
            subprocess.run(["ssh-keygen", "-qt", "ed25519", "-N", "", "-f", str(key)], check=True)
            public = key.with_suffix(".pub")
            expected.extend(fingerprints(public))
            public_keys.append(b" ".join(public.read_bytes().split()[:2]))
        original, independent, managed = public_keys
        managed += b" " + LINE.split()[2].encode()
        self.keys.write_bytes(original + b"\n")
        actual_write = os.write

        def append_during_write(fd, value):
            with self.keys.open("ab") as other:
                other.write(independent)
            return actual_write(fd, value)

        with patch("os.write", side_effect=append_during_write) as write:
            self.assertEqual(change({"action": "add", "line": managed.decode()}), {"added": 1})
            self.assertEqual(write.call_count, 1)
        self.assertEqual(fingerprints(self.keys), expected)
        self.assertEqual(self.keys.read_bytes(), original + b"\n" + independent + b"\n" + managed + b"\n")

    def test_old_rollback_action_is_rejected_without_truncating(self):
        change({"action": "add", "line": LINE})
        with self.keys.open("ab") as stream:
            stream.write(b"# independently appended\n")
        changed = self.keys.read_bytes()
        with patch("os.ftruncate", side_effect=AssertionError("unexpected truncate")):
            with self.assertRaises(ValueError):
                change({"action": "rollback", "line": LINE, "receipt": [0, 0, 0, "unused"]})
        self.assertEqual(self.keys.read_bytes(), changed)

    def test_symlink_refused(self):
        alternate = self.keys.with_name("alternate")
        self.keys.rename(alternate)
        self.keys.symlink_to(alternate)
        with self.assertRaises(OSError):
            change({"action": "add", "line": LINE})
        self.assertEqual(alternate.read_bytes(), self.original)
