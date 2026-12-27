"""Small fixed operations for the server card. Only workload control runs under sudo."""
import fcntl
import hashlib
import json
import os
import pathlib
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time

UNITS = ("ssh", "docker", "nginx", "ufw", "fail2ban", "postgresql", "mysql", "mariadb")
FILE_LIMIT = 32 * 1024


def status():
    memory = {}
    for line in pathlib.Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        if key in ("MemTotal", "MemAvailable"):
            memory[key] = int(value.split()[0]) * 1024
    disk = shutil.disk_usage("/")
    services = {}
    if shutil.which("systemctl"):
        for unit in UNITS:
            result = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True, timeout=5)
            services[unit] = result.stdout.strip() or "unknown"
    return {"hostname": os.uname().nodename, "checkedAt": int(time.time()),
            "uptimeSeconds": int(float(pathlib.Path("/proc/uptime").read_text().split()[0])),
            "diskTotal": disk.total, "diskFree": disk.free, "memTotal": memory["MemTotal"],
            "memAvailable": memory["MemAvailable"], "load": os.getloadavg(), "services": services}


def journal(unit):
    if unit not in UNITS:
        raise ValueError("Choose a supported system service")
    cmd = ["journalctl", "--no-pager", "--quiet", "-u", unit + ".service", "-n", "30",
           "--output=short-iso", "--truncate-newline"]
    result = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=10)
    if result.returncode:
        raise ValueError("Cannot read journal for this SSH user")
    return {"unit": unit, "lines": [line[:1024] for line in result.stdout.splitlines()[-30:]]}


def read_entry(directory, name):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=directory), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Choose a regular text file")
        data = stream.read(FILE_LIMIT + 1)
    if len(data) > FILE_LIMIT or b"\x00" in data:
        raise ValueError("Only UTF-8 text files up to 32 KiB are supported")
    return {"name": name, "text": data.decode("utf-8"), "revision": hashlib.sha256(data).hexdigest()}


def files(payload):
    folder = pathlib.Path.home() / "reforge-files"
    op = payload["op"]
    if op not in ("list", "read", "save"):
        raise ValueError("Unknown file operation")
    if op == "save":
        folder.mkdir(mode=0o700, exist_ok=True)
    if not folder.exists() and op == "list":
        return {"files": []}
    directory = os.open(folder, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
    try:
        if op == "list":
            with os.scandir(directory) as entries:
                names = sorted(entry.name for entry in entries if valid_name(entry.name) and entry.is_file(follow_symlinks=False))
            return {"files": names[:500]}
        name = payload["name"]
        if not valid_name(name):
            raise ValueError("Use a filename without directories or a leading dot")
        if op == "read":
            return read_entry(directory, name)
        data = payload["text"].encode("utf-8")
        if len(data) > FILE_LIMIT or b"\x00" in data:
            raise ValueError("Text must fit within 32 KiB")
        fcntl.flock(directory, fcntl.LOCK_EX)
        try:
            revision = read_entry(directory, name)["revision"]
        except FileNotFoundError:
            revision = None
        if revision != payload["revision"]:
            raise ValueError("File changed. Reopen it before saving")
        temp = ".write-" + secrets.token_hex(12)
        with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory), "wb") as stream:
            try:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
                if revision is None:
                    os.link(temp, name, src_dir_fd=directory, dst_dir_fd=directory)
                else:
                    os.replace(temp, name, src_dir_fd=directory, dst_dir_fd=directory)
            finally:
                try:
                    os.unlink(temp, dir_fd=directory)
                except FileNotFoundError:
                    pass
        return {"name": name, "revision": hashlib.sha256(data).hexdigest()}
    finally:
        os.close(directory)


def valid_name(value):
    return isinstance(value, str) and re.fullmatch(r"[\w-][\w .-]{0,99}", value)


def docker(args):
    result = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=180)
    if result.returncode:
        raise ValueError("Docker command failed. Refresh inventory and check the service on the server")
    return result.stdout.strip()


def workload(payload):
    op, kind, value = payload["op"], payload["kind"], payload["value"]
    if op not in ("start", "stop", "restart"):
        raise ValueError("Unknown workload operation")
    if kind == "container" and re.fullmatch("[a-f0-9]{12,64}", value):
        docker([op, value])
    elif kind == "project" and re.fullmatch("[a-z0-9][a-z0-9_-]*", value):
        ids = docker(["ps", "-aq", "--filter", "label=com.docker.compose.project=" + value]).split()
        if not ids:
            raise ValueError("Compose project no longer exists")
        containers = json.loads(docker(["inspect", *ids]))
        origins = {(item["Config"]["Labels"]["com.docker.compose.project.working_dir"],
                    item["Config"]["Labels"]["com.docker.compose.project.config_files"]) for item in containers}
        if len(origins) != 1:
            raise ValueError("Compose project has inconsistent working directories")
        root, filelist = origins.pop()
        directory = pathlib.Path(root).resolve(strict=True)
        args = ["compose", "--project-directory", str(directory), "-p", value]
        for name in filelist.split(","):
            path = pathlib.Path(name).resolve(strict=True)
            if not path.is_relative_to(directory) or not path.is_file():
                raise ValueError("Compose files must be inside the project directory")
            args += ["-f", str(path)]
        docker([*args, op])
    else:
        raise ValueError("Invalid workload")
    return {"operation": op, "kind": kind, "value": value}


def handle(payload):
    action = payload["action"]
    if action == "status":
        return status()
    if action == "journal":
        return journal(payload["unit"])
    if action == "files":
        return files(payload)
    if action == "workload":
        return workload(payload)
    raise ValueError("Unknown management operation")


if __name__ == "__main__":
    try:
        print(json.dumps(handle(json.load(sys.stdin))))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        # Never include file contents, subprocess stderr or command arguments.
        print("ReForge: " + (str(error) if type(error) is ValueError else type(error).__name__), file=sys.stderr)
        sys.exit(1)
