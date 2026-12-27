"""Read one Linux status snapshot as the SSH user."""
import json
import math
import os
from pathlib import Path
import subprocess

SERVICES = ("ssh", "docker", "nginx", "ufw", "fail2ban", "postgresql", "mysql", "mariadb")
STATES = {"active", "inactive", "failed", "activating", "deactivating", "reloading", "maintenance", "refreshing"}


def read_or_unknown(read):
    try:
        return read()
    except (OSError, ValueError, IndexError):
        return None


def memory():
    values = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        field, _, value = line.partition(":")
        if field in {"MemTotal", "MemAvailable"}:
            values[field] = read_or_unknown(lambda: int(value.split()[0]) * 1024)
    return {"total": values.get("MemTotal"), "available": values.get("MemAvailable")}


def disk():
    fs = os.statvfs("/")
    return {"total": fs.f_blocks * fs.f_frsize, "available": fs.f_bavail * fs.f_frsize}


def service_state(name):
    try:
        result = subprocess.run(
            ["systemctl", "show", "--no-pager", "--property=LoadState,ActiveState", name + ".service"],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=0.8, check=True,
        )
        properties = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        state = properties.get("ActiveState")
        return state if properties.get("LoadState") == "loaded" and state in STATES else None
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None


def snapshot():
    services = dict.fromkeys(SERVICES)
    # This path is absent on Linux environments that did not boot with systemd.
    if Path("/run/systemd/system").is_dir():
        services = {name: service_state(name) for name in SERVICES}
    load = read_or_unknown(os.getloadavg)
    return {
        "uptimeSeconds": read_or_unknown(lambda: int(float(Path("/proc/uptime").read_text().split()[0]))),
        "memory": read_or_unknown(memory),
        "disk": read_or_unknown(disk),
        "load": list(load) if load and all(math.isfinite(value) for value in load) else None,
        "services": services,
    }


if __name__ == "__main__":
    print(json.dumps(snapshot(), allow_nan=False))
