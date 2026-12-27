import fcntl
import hashlib
import io
import pathlib
import shutil
import tarfile
import tempfile
import uuid

ROOT = pathlib.Path("/var/lib/reforge")
MAX_ARCHIVE = 20 * 1024 ** 3

def backup_id(value):
    return str(uuid.UUID(value))

def safe_tree(path):
    path = pathlib.Path(path)
    if path.is_symlink():
        raise RuntimeError("Symlinks are not supported in recovery snapshots")
    for directory, dirs, files in os.walk(path, followlinks=False):
        for name in dirs + files:
            child = pathlib.Path(directory) / name
            if child.is_symlink() or not (child.is_dir() or child.is_file()):
                raise RuntimeError("Snapshot source contains a symlink or special file")

def resolve_projects(paths):
    details = inventory()
    if details["osId"] != "ubuntu" or not details["compose"]:
        raise RuntimeError("Ubuntu with Docker Compose is required")
    all_ids = run(["docker", "ps", "-aq"]).split()
    all_containers = json.loads(run(["docker", "inspect"] + all_ids)) if all_ids else []
    projects = []
    covered = set()
    captured_volumes = {}
    for index, raw in enumerate(paths):
        directory = pathlib.Path(raw)
        path = str(directory.resolve())
        if path != raw or not directory.is_dir() or directory.is_symlink():
            raise RuntimeError("Project path must be an existing canonical directory")
        members = [c for c in all_containers if (c["Config"].get("Labels") or {}).get("com.docker.compose.project.working_dir") == path]
        if not members:
            raise RuntimeError("Selected directory has no discovered Compose containers")
        labels = members[0]["Config"]["Labels"]
        name = labels["com.docker.compose.project"]
        files = labels.get("com.docker.compose.project.config_files", "").split(",")
        if not files or any(not f or not pathlib.Path(f).resolve().is_relative_to(directory) for f in files):
            raise RuntimeError("Compose files must be inside the selected project directory")
        compose_args = ["docker", "compose", "--project-directory", path, "-p", name]
        for file in files:
            compose_args += ["-f", file]
        config = json.loads(run(compose_args + ["config", "--format", "json"]))
        if any(network.get("external") for network in config.get("networks", {}).values()):
            raise RuntimeError("External Docker networks need a separate recovery plan")
        if any(volume.get("external") for volume in config.get("volumes", {}).values()):
            raise RuntimeError("External volumes are not supported by this snapshot format")
        pins = {}
        for service, settings in config["services"].items():
            service_containers = [c for c in members if c["Config"]["Labels"].get("com.docker.compose.service") == service]
            if not service_containers:
                raise RuntimeError("Every Compose service must have an existing container")
            image_info = json.loads(run(["docker", "image", "inspect", service_containers[0]["Image"]]))[0]
            digests = image_info.get("RepoDigests") or []
            if not digests:
                raise RuntimeError("Every service needs a registry image with a digest; publish locally built images first")
            pins[service] = digests[0]
            settings["image"] = digests[0]
            settings.pop("build", None)
            settings.pop("pull_policy", None)
            for mount in settings.get("volumes", []):
                if mount.get("type") == "bind":
                    source = pathlib.Path(mount["source"]).resolve()
                    if not source.is_relative_to(directory):
                        raise RuntimeError("Bind mount outside selected project: " + str(source))
                    mount["source"] = {"projectRelative": str(source.relative_to(directory))}
            for section in ["configs", "secrets"]:
                for item in settings.get(section, []):
                    # Service references are resolved against top-level definitions below.
                    if not isinstance(item, (str, dict)):
                        raise RuntimeError("Unsupported Compose secret/config reference")
        for section in ["configs", "secrets"]:
            for entry in config.get(section, {}).values():
                if entry.get("external") or entry.get("environment"):
                    raise RuntimeError("External or environment-backed Compose secrets/configs need a separate recovery plan")
                if "file" in entry:
                    file = pathlib.Path(entry["file"]).resolve()
                    if not file.is_relative_to(directory):
                        raise RuntimeError("Secret/config file outside selected project")
                    entry["file"] = {"projectRelative": str(file.relative_to(directory))}
        for container in members:
            if container["State"]["Status"] not in ["running", "exited", "created"]:
                raise RuntimeError("Container has unsupported state; resolve before backup")
            covered.add(container["Id"])
            for mount in container.get("Mounts", []):
                if mount["Type"] == "bind":
                    if not pathlib.Path(mount["Source"]).resolve().is_relative_to(directory):
                        raise RuntimeError("Container bind mount lies outside its project")
                elif mount["Type"] == "volume":
                    volume = json.loads(run(["docker", "volume", "inspect", mount["Name"]]))[0]
                    if not (volume.get("Labels") or {}).get("com.docker.compose.volume"):
                        raise RuntimeError("Anonymous volumes are not supported; declare named Compose volumes")
                    if volume["Driver"] != "local" or volume.get("Options"):
                        raise RuntimeError("Only default local Docker volumes are supported")
                    if volume["Name"] not in captured_volumes:
                        captured_volumes[volume["Name"]] = {"name": volume["Name"], "mountpoint": volume["Mountpoint"], "archive": "volumes/" + str(len(captured_volumes))}
                elif mount["Type"] != "tmpfs":
                    raise RuntimeError("Unsupported container mount")
        projects.append({"index": index, "name": name, "sourcePath": path, "config": config, "imagePins": pins, "containers": members})
    # Shared volumes with nonselected workloads cannot be captured consistently.
    for container in all_containers:
        if container["Id"] not in covered and any(m.get("Name") in captured_volumes for m in container.get("Mounts", [])):
            raise RuntimeError("Volume is shared with a workload outside the snapshot")
    warnings = list(details["warnings"])
    if any(c["Id"] not in covered for c in all_containers):
        warnings.append("Some Docker workloads are outside selected projects")
    running = [c["Id"] for p in projects for c in p["containers"] if c["State"]["Running"]]
    return details, projects, list(captured_volumes.values()), running, warnings

def database_dumps(projects, destination):
    output = []
    for project in projects:
        for container in project["containers"]:
            image = container["Config"]["Image"].lower()
            args = None
            engine = None
            if "postgres" in image and container["State"]["Running"]:
                engine = "postgresql"
                script = 'if [ -n "$POSTGRES_PASSWORD_FILE" ]; then PGPASSWORD=$(cat "$POSTGRES_PASSWORD_FILE") || exit 1; else PGPASSWORD="$POSTGRES_PASSWORD"; fi; export PGPASSWORD; exec pg_dumpall --no-password -U "${POSTGRES_USER:-postgres}"'
                args = ["docker", "exec", container["Id"], "sh", "-c", script]
            elif ("mysql" in image or "mariadb" in image) and container["State"]["Running"]:
                engine = "mysql"
                binary = "mariadb-dump" if "mariadb" in image else "mysqldump"
                script = 'file="${MYSQL_ROOT_PASSWORD_FILE:-$MARIADB_ROOT_PASSWORD_FILE}"; if [ -n "$file" ]; then MYSQL_PWD=$(cat "$file") || exit 1; else MYSQL_PWD="${MYSQL_ROOT_PASSWORD:-$MARIADB_ROOT_PASSWORD}"; fi; export MYSQL_PWD; exec ' + binary + ' -uroot --all-databases --single-transaction --routines --events'
                args = ["docker", "exec", container["Id"], "sh", "-c", script]
            if args:
                filename = container["Id"][:12] + ".sql"
                with open(destination / filename, "wb") as stream:
                    result = subprocess.run(args, stdout=stream, stderr=subprocess.PIPE, timeout=600)
                if result.returncode:
                    raise RuntimeError("Database dump failed; inspect database credentials on source")
                output.append({"service": container["Config"]["Labels"].get("com.docker.compose.service"), "engine": engine, "file": "dumps/" + filename})
    return output

class SnapshotWriter:
    def __init__(self, stream):
        self.stream = stream
        self.sha256 = hashlib.sha256()

    def write(self, data):
        if self.stream.tell() + len(data) > MAX_ARCHIVE:
            raise RuntimeError("Snapshot exceeds size limit")
        self.stream.write(data)
        self.sha256.update(data)
        return len(data)

    def tell(self):
        return self.stream.tell()

def archive_member(member):
    # Check the entry tar actually selected, including files created after preflight.
    if not (member.isdir() or member.isfile()):
        raise RuntimeError("Snapshot source contains a link or special file")
    return member

def restart_source(running):
    try:
        run(["docker", "start"] + running, timeout=180)
    except Exception:
        failed = []
        for container in running:
            try:
                run(["docker", "start", container], timeout=180)
            except Exception:
                failed.append(container)
        if failed:
            raise RuntimeError("Source restart incomplete; inspect source-restart.json and container states")

def prepare_snapshot(payload):
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another source snapshot is active")
        return prepare_locked(payload)
    finally:
        os.close(directory)

def prepare_locked(payload):
    ident = backup_id(payload["backupId"])
    archive = ROOT / (ident + ".tar")
    restart_marker = ROOT / "source-restart.json"
    if restart_marker.exists():
        raise RuntimeError("Inspect source-restart.json from an interrupted snapshot before retrying")
    if archive.exists():
        raise RuntimeError("Backup id already exists")
    details, projects, volumes, running, warnings = resolve_projects(payload["paths"])
    manifest = {"version": 1, "backupId": ident, "createdAt": datetime.now(timezone.utc).isoformat(),
        "sourceMachineId": details["machineId"], "scope": "selected-compose-projects",
        "projects": [{k: v for k, v in p.items() if k != "containers"} for p in projects],
        "volumes": volumes, "warnings": warnings, "healthChecks": payload["healthChecks"]}
    with tempfile.TemporaryDirectory(prefix="stage-", dir=ROOT) as stage:
        stage = pathlib.Path(stage)
        dumps = stage / "dumps"
        dumps.mkdir(mode=0o700)
        manifest["databaseDumps"] = database_dumps(projects, dumps)
        for project in projects:
            safe_tree(project["sourcePath"])
        pending = stage / "snapshot.tar"
        with open(os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            writer = SnapshotWriter(stream)
            try:
                if running:
                    with restart_marker.open("x") as marker:
                        json.dump({"backupId": ident, "containers": running}, marker)
                        marker.flush()
                        os.fsync(marker.fileno())
                    run(["docker", "stop", "-t", "60"] + running, timeout=180)
                for volume in volumes:
                    safe_tree(volume["mountpoint"])
                with tarfile.open(fileobj=writer, mode="w", dereference=False) as tar:
                    data = json.dumps(manifest).encode()
                    member = tarfile.TarInfo("manifest.json")
                    member.size = len(data)
                    member.mode = 0o600
                    tar.addfile(member, io.BytesIO(data))
                    for project in projects:
                        tar.add(project["sourcePath"], arcname="projects/" + str(project["index"]), filter=archive_member)
                    for volume in volumes:
                        tar.add(volume["mountpoint"], arcname=volume["archive"], filter=archive_member)
                    tar.add(dumps, arcname="dumps", filter=archive_member)
                stream.flush()
            finally:
                if running and restart_marker.exists():
                    restart_source(running)
                    restart_marker.unlink()
        size = pending.stat().st_size
        # A download can only see the completed archive, after the source restart.
        os.link(pending, archive)
    return {"backupId": ident, "bytes": size, "sha256": writer.sha256.hexdigest(), "createdAt": manifest["createdAt"],
        "sourceMachineId": manifest["sourceMachineId"], "projects": [{"name": p["name"], "path": p["sourcePath"], "images": p["imagePins"]} for p in projects],
        "volumes": [v["name"] for v in volumes], "databaseDumps": manifest["databaseDumps"],
        "warnings": warnings, "healthChecks": payload["healthChecks"], "scope": manifest["scope"]}

def stream_snapshot(payload):
    archive = ROOT / (backup_id(payload["backupId"]) + ".tar")
    with archive.open("rb") as source:
        shutil.copyfileobj(source, sys.stdout.buffer)
    return None

def cleanup_snapshot(payload):
    (ROOT / (backup_id(payload["backupId"]) + ".tar")).unlink(missing_ok=True)
    return {"cleaned": True}
