"""Apply one dedicated Ed25519 key as the authenticated user."""
import base64
import fcntl
import json
from itertools import islice
import os
import pathlib
import re
import shlex
import stat
import sys

LIMIT = 1024 * 1024


def snapshot(fd):
    value = os.pread(fd, LIMIT + 1, 0)
    if len(value) > LIMIT:
        raise ValueError()
    return value


def has_key(data, blob):
    for line in data.decode("utf-8", errors="surrogateescape").splitlines():
        if line.lstrip().startswith("#"):
            continue
        fields = shlex.shlex(line, posix=True)
        fields.whitespace_split = True
        fields.commenters = ""
        first = list(islice(fields, 2))
        if first == ["ssh-ed25519", blob] or (len(first) == 2 and first[1] == "ssh-ed25519" and next(fields, None) == blob):
            return True
    return False


def change(payload):
    line = payload["line"]
    if not re.fullmatch(r"ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI[A-Za-z0-9+/]{43} reforge-[a-f0-9-]{36}", line):
        raise ValueError()
    if payload["action"] != "add":
        raise ValueError()
    home = pathlib.Path.home()
    if not home.is_absolute() or home.resolve() != home:
        raise ValueError()
    folder = home / ".ssh"
    folder.mkdir(mode=0o700, exist_ok=True)
    with_fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(with_fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise ValueError()
        flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_APPEND
        flags |= os.O_CREAT
        fd = os.open("authorized_keys", flags, 0o600, dir_fd=with_fd)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1 or info.st_mode & 0o022:
                raise ValueError()
            data = snapshot(fd)
            if has_key(data, line.split()[1]):
                return {"added": 0}
            # A writer that ignores flock can append an unterminated line after snapshot().
            append = b"\n" + line.encode() + b"\n"
            if len(data) + len(append) > LIMIT or os.write(fd, append) != len(append):
                raise ValueError()
            os.fsync(fd)
            return {"added": 1}
        finally:
            os.close(fd)
    finally:
        os.close(with_fd)


if __name__ == "__main__":
    try:
        print(json.dumps(change(json.loads(base64.b64decode(sys.argv[1])))))
    except (OSError, ValueError, KeyError):
        sys.exit(1)
