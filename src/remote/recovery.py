import re
import time
import urllib.error
import urllib.parse
import urllib.request

DESTINATION_ROOT = pathlib.Path("/opt/reforge")
RESTORE_HEALTH_TIMEOUT = 180
RESTORE_HEALTH_INTERVAL = 3


def validate_members(members):
    seen = set()
    size = 0
    if len(members) > 200000:
        raise RuntimeError("Too many archive entries")
    for member in members:
        path = pathlib.PurePosixPath(member.name)
        if (str(path) != member.name or path.is_absolute() or ".." in path.parts or
                not path.parts or path.parts[0] not in ("manifest.json", "projects", "volumes", "dumps")):
            raise RuntimeError("Unsafe archive path")
        if member.name in seen:
            raise RuntimeError("Duplicate archive entry")
        seen.add(member.name)
        if member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE, tarfile.DIRTYPE) or member.size < 0:
            raise RuntimeError("Links and special files are not supported")
        size += member.size
        if size > MAX_ARCHIVE:
            raise RuntimeError("Unpacked archive exceeds limit")


def clean_target(source_machine_id, own_stage=None):
    data = inventory()
    if data["machineId"] == source_machine_id:
        raise RuntimeError("Recovery to the source machine is forbidden")
    if not source_machine_id or not data["machineId"] or data["osId"] != "ubuntu" or not data["compose"]:
        raise RuntimeError("Prepare an identified Ubuntu target with Docker Compose first")
    if not data["hostDatabasesChecked"]:
        raise RuntimeError("Cannot verify target database service state")
    if data["containers"] or data["volumes"] or data["hostDatabases"]:
        raise RuntimeError("Recovery target must have no containers, volumes or host databases")
    networks = run(["docker", "network", "ls", "--format", "{{.Name}}"]).splitlines()
    if not networks or set(networks) - {"bridge", "host", "none"}:
        raise RuntimeError("Recovery target must have only the default Docker networks")
    for directory in (ROOT, DESTINATION_ROOT):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise RuntimeError("Unsafe recovery directory")
    if DESTINATION_ROOT.exists() and any(DESTINATION_ROOT.iterdir()):
        raise RuntimeError("Target already contains recovery files")
    if ROOT.exists() and any(p.name.startswith("restore-") and p != own_stage for p in ROOT.iterdir()):
        raise RuntimeError("Target has a previous recovery attempt; inspect before retrying")
    return data


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_check(check):
    parsed = urllib.parse.urlparse(check["url"])
    if (parsed.scheme not in ("http", "https") or parsed.hostname not in ("localhost", "127.0.0.1", "::1") or
            parsed.username is not None or parsed.password is not None or parsed.fragment or
            type(check.get("status")) is not int or not 200 <= check["status"] <= 399):
        raise RuntimeError("Recovery check must address target localhost with a valid expected status")
    _ = parsed.port  # Reject invalid port syntax before creating workloads.


def health_check(check):
    validate_check(check)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(check["url"], timeout=5) as response:
            status = response.status
    except urllib.error.HTTPError as error:
        status = error.code
        error.close()
    except (urllib.error.URLError, TimeoutError, OSError):
        status = None
    return {"url": check["url"], "expected": check["status"], "actual": status, "passed": status == check["status"]}


def remap_config(config, destination, staged=None):
    def remap(ref, file=False):
        relative = pathlib.PurePosixPath(ref["projectRelative"])
        if relative.is_absolute() or ".." in relative.parts:
            raise RuntimeError("Unsafe project path in recovery config")
        if staged is not None:
            source = staged / relative
            if not (source.is_file() if file else source.exists()):
                raise RuntimeError("Archive is missing a referenced project file or bind mount")
        return str(destination / relative)

    for service in config["services"].values():
        for mount in service.get("volumes", []):
            if mount.get("type") == "bind":
                mount["source"] = remap(mount["source"])
    for section in ("secrets", "configs"):
        for definition in config.get(section, {}).values():
            if "file" in definition:
                definition["file"] = remap(definition["file"], file=True)
    return config


def unpack_snapshot(archive, unpack, payload):
    with tarfile.open(archive, "r:") as tar:
        members = []
        for member in tar:
            members.append(member)
            if len(members) > 200000:
                raise RuntimeError("Too many archive entries")
        validate_members(members)
        # tarfile accepts some archives truncated exactly on an entry boundary.
        tar.fileobj.seek(tar.offset)
        if tar.fileobj.read(1024) != bytes(1024):
            raise RuntimeError("Archive is incomplete (missing tar end marker)")
        entry = tar.getmember("manifest.json")
        if not entry.isfile() or entry.size > 32 * 1024**2:
            raise RuntimeError("Invalid recovery manifest")
        with tar.extractfile(entry) as stream:
            manifest = json.load(stream)
        if (manifest.get("version") != 1 or manifest.get("backupId") != payload["backupId"] or
                manifest.get("sourceMachineId") != payload["sourceMachineId"] or
                manifest.get("scope") != "selected-compose-projects"):
            raise RuntimeError("Recovery manifest does not match backup")
        if not 1 <= len(manifest["healthChecks"]) <= 20 or not 1 <= len(manifest["projects"]) <= 20:
            raise RuntimeError("Application HTTP health checks and selected projects are required")
        for check in manifest["healthChecks"]:
            validate_check(check)
        # Only validated, canonical, unique regular files/directories enter private empty staging.
        tar.extractall(unpack, members=members, numeric_owner=True, filter="fully_trusted")
    return manifest


def recovery_plan(manifest, unpack, stage):
    projects = []
    names, indices = set(), set()
    volume_owners = {}
    for project in manifest["projects"]:
        index, name = project["index"], project["name"]
        if (type(index) is not int or index < 0 or index in indices or name in names or
                not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name)):
            raise RuntimeError("Invalid or duplicate recovery project")
        names.add(name)
        indices.add(index)
        source = unpack / "projects" / str(index)
        if not source.is_dir():
            raise RuntimeError("Archive is missing a project directory")
        destination = DESTINATION_ROOT / str(index)
        config = remap_config(project["config"], destination, source)
        if not config["services"]:
            raise RuntimeError("Recovery project has no services")
        for service in config["services"].values():
            for mount in service.get("volumes", []):
                if mount.get("type") == "volume":
                    key = mount["source"]
                    definition = config["volumes"][key]
                    if definition.get("external") or definition.get("driver_opts"):
                        raise RuntimeError("Only managed local volumes can be recovered")
                    volume = definition.get("name") or f"{name}_{key}"
                    volume_owners.setdefault(volume, set()).add((name, key))
        config_name = f"recovery-{index}.json"
        staged_config = stage / config_name
        staged_config.write_text(json.dumps(config))
        os.chmod(staged_config, 0o600)
        prefix = ["docker", "compose", "--project-directory"]
        run(prefix + [str(source), "-p", name, "-f", str(staged_config), "config", "--quiet"])
        command = prefix + [str(destination), "-p", name, "-f", str(DESTINATION_ROOT / config_name)]
        projects.append((source, destination, staged_config, command, name, set(config["services"])))

    volumes, archived, seen = [], set(), set()
    for volume in manifest["volumes"]:
        name, archive = volume["name"], volume["archive"]
        if (name not in volume_owners or name in seen or archive in archived or
                not re.fullmatch(r"volumes/[0-9]+", archive) or not (unpack / archive).is_dir()):
            raise RuntimeError("Archive is missing or misidentifies a named volume")
        archived.add(archive)
        seen.add(name)
        volumes.append((name, unpack / archive, volume_owners[name]))
    if set(volume_owners) != seen:
        raise RuntimeError("Archive is missing a named volume")
    for dump in manifest["databaseDumps"]:
        file = dump["file"]
        if not re.fullmatch(r"dumps/[a-f0-9]{12}\.sql", file) or not (unpack / file).is_file():
            raise RuntimeError("Archive is missing a database dump")
    return projects, volumes


def restore_volumes(volumes):
    for name, source, owners in volumes:
        value = json.loads(run(["docker", "volume", "inspect", name]))[0]
        labels = value.get("Labels") or {}
        target = pathlib.Path(value["Mountpoint"])
        if (value["Name"] != name or value["Driver"] != "local" or value.get("Options") or
                (labels.get("com.docker.compose.project"), labels.get("com.docker.compose.volume")) not in owners or
                not target.is_absolute() or target != target.resolve() or not target.is_dir()):
            raise RuntimeError("Docker did not create the expected managed local volume")
        for child in target.iterdir():
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
        for child in source.iterdir():
            shutil.move(str(child), target / child.name)
        os.chown(target, source.stat().st_uid, source.stat().st_gid)
        os.chmod(target, source.stat().st_mode & 0o7777)


def recovery_health(projects, health_checks):
    deadline = time.monotonic() + RESTORE_HEALTH_TIMEOUT
    while True:
        services = []
        for _, _, _, command, project_name, expected in projects:
            ids = run(command + ["ps", "-aq"]).split()
            seen = set()
            for item in (json.loads(run(["docker", "inspect"] + ids)) if ids else []):
                labels = item["Config"]["Labels"]
                service = labels.get("com.docker.compose.service")
                health = (item["State"].get("Health") or {}).get("Status")
                belongs = labels.get("com.docker.compose.project") == project_name and service in expected
                if belongs:
                    seen.add(service)
                services.append({"name": item["Name"].lstrip("/"), "state": item["State"]["Status"], "health": health,
                    "passed": belongs and item["State"]["Running"] and health in (None, "healthy")})
            for service in sorted(expected - seen):
                services.append({"name": f"{project_name}/{service}", "state": "missing", "health": None, "passed": False})
        checks = [health_check(check) for check in health_checks]
        passed = bool(services) and all(s["passed"] for s in services) and all(c["passed"] for c in checks)
        if passed or time.monotonic() >= deadline:
            return passed, services, checks
        time.sleep(RESTORE_HEALTH_INTERVAL)


def recover_snapshot(payload):
    ident = backup_id(payload["backupId"])
    clean_target(payload["sourceMachineId"])
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    # mkdir claims the entire machine across concurrent worker processes and backup IDs.
    stage = ROOT / "restore-active"
    stage.mkdir(mode=0o700)
    archive = stage / "snapshot.tar"
    started = time.monotonic()
    try:
        total = 0
        digest = hashlib.sha256()
        with archive.open("xb") as stream:
            os.chmod(archive, 0o600)
            while chunk := sys.stdin.buffer.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_ARCHIVE:
                    raise RuntimeError("Uploaded archive exceeds limit")
                digest.update(chunk)
                stream.write(chunk)
        if digest.hexdigest() != payload["sha256"]:
            raise RuntimeError("Uploaded archive checksum mismatch")
        unpack = stage / "unpack"
        unpack.mkdir(mode=0o700)
        manifest = unpack_snapshot(archive, unpack, payload)
        projects, volumes = recovery_plan(manifest, unpack, stage)
        target = clean_target(payload["sourceMachineId"], own_stage=stage)
        DESTINATION_ROOT.mkdir(mode=0o700, exist_ok=True)
        for source, destination, staged_config, command, _, _ in projects:
            shutil.move(str(source), destination)
            shutil.move(str(staged_config), DESTINATION_ROOT / staged_config.name)
            run(command + ["create", "--no-build"], timeout=900)
        restore_volumes(volumes)
        for _, _, _, command, _, _ in projects:
            run(command + ["up", "-d", "--no-build"], timeout=300)
        passed, services, checks = recovery_health(projects, manifest["healthChecks"])
        return {"passed": passed, "backupId": ident, "targetMachineId": target["machineId"],
            "checkedAt": datetime.now(timezone.utc).isoformat(), "durationSeconds": round(time.monotonic() - started),
            "scope": manifest["scope"], "warnings": manifest["warnings"], "services": services, "checks": checks,
            "restorePath": str(DESTINATION_ROOT)}
    finally:
        shutil.rmtree(stage, ignore_errors=True)
