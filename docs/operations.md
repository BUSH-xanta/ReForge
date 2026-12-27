# Operator guide

## Start

Run Node.js 24+ and an OpenSSH client on the control-plane host:

```sh
npm ci --omit=optional
npm run setup
npm start
```

Open http://127.0.0.1:8787 and enter REFORGE_TOKEN from .env. setup refuses to overwrite an existing .env. Keep REFORGE_BACKUP_KEY separately: losing it makes archives unrecoverable. Archive encryption does not protect the control-plane SQLite inventory; restrict access to its data directory.

The server needs Python 3, root or passwordless sudo. Independently verify the SSH host fingerprint in the add-server wizard. The wizard stores a public host key pin for subsequent OpenSSH operations on that profile. Legacy profiles continue to use the local OpenSSH known_hosts. For ongoing operations, use an existing SSH key that works with noninteractive OpenSSH.

The web UI stores the token in sessionStorage for the tab. Use an SSH tunnel or an HTTPS reverse proxy if accessing the UI remotely. API requests use Authorization: Bearer TOKEN. Do not put tokens in URLs.

## Upgrade a verified password profile

Open the server profile and select «Настроить SSH-ключ». ReForge creates an Ed25519 key in its private data directory and shows its fingerprint. Enter the SSH password and confirm installation. The password is used only during this attempt. ReForge appends one public key to the authenticated user's `~/.ssh/authorized_keys` and switches the profile only after a separate pinned SSH login with the new key.

If login fails or the reply is lost, the profile stays in password mode. The UI shows the public key and the confirmed or unknown number of appended keys. An attempt can leave the public key in `~/.ssh/authorized_keys`. Retry with the same key, or compare the displayed public key and fingerprint through a trusted console and remove only the matching line by hand. ReForge writes the public key once with O_APPEND and a newline on both sides, independent of the file snapshot. The advisory flock coordinates writers that take the same lock. Writers that ignore it can insert the same key concurrently and create a duplicate. If another process overwrites or truncates the file, ReForge cannot guarantee that the original bytes are preserved. Avoid concurrent manual edits during setup. The concurrency regression uses OpenSSH ssh-keygen from openssh-client on the Linux CI runner.

Discovery, backup, restore to a target and enabling a schedule require a key profile. An existing schedule can be disabled from a password profile. Legacy key profiles remain supported.

The old automated Deploy action is disabled. Prepare Ubuntu and Docker separately for backup and recovery.

## Discover → Protect

Discover lists Docker containers, Compose projects, volume names, ports, domain labels and detected PostgreSQL/MySQL/MariaDB services. It never returns container environment values.

Backup selects existing project directories under /opt, /srv or /home. Supported workloads use default local named volumes, files inside their project directory, and registry images with digests. Compose configurations are rendered and images pinned in the manifest.

ReForge creates logical dumps for running recognized database containers, then briefly stops all running selected containers. It captures project files (including .env), cold volume contents and dumps into a tar archive, then restarts only the containers it stopped. Failed backup operations also attempt source restart.

The dump and cold snapshot are captured at different times; recovery uses cold volume contents. SQL dumps are an additional export, not automatically imported or cross-version tested.

Unsupported inputs fail rather than being silently skipped: external volumes/networks, anonymous volumes, bind mounts outside project directories, symlinks/special files, and unpublished locally built images. Existing host databases and unselected workloads are reported as uncovered.

Snapshots are AES-256-GCM encrypted at rest on the control plane. Plaintext temporarily exists on the source in /var/lib/reforge and on the control plane during authenticated recovery, with restrictive permissions. Normal completion cleans it up. After a power loss or forced termination, inspect those temporary directories. Provision enough free space for source tar, encrypted local archive and recovery staging.

Initial archive limit is 20 GiB. No automatic retention deletion is implemented.

## Storage

REFORGE_STORAGE=local keeps archives under data/backups. s3 and sftp mirror each encrypted archive and retain the local copy. A mirror failure retains that local backup and fails the job with a replication warning.

S3 uses HTTPS, path-style bucket requests and Signature V4. Configure endpoint, bucket, region and credentials in .env. Initial single-object upload limit is 5 GiB; multipart upload is not implemented. Signing is tested against the [published AWS example](https://docs.aws.amazon.com/AmazonS3/latest/developerguide/sig-v4-header-based-auth.html).

SFTP needs an existing writable remote directory and a separately verified host key in known_hosts. Upload uses a .partial name and renames it after completion.

If a local file is missing, recovery retrieves it using the persisted external location and matching current storage configuration, then authenticates it before uploading to a target. Preserve SQLite along with the encryption key; external archives do not replicate the control-plane registry.

## Recover

Add a separate empty Ubuntu target, prepare Docker/Compose, then choose a backup and type the target name. Recovery refuses the source machine (checked by machine-id), any existing containers/volumes/host databases, and existing ReForge restore files.

At least one application HTTP check on target localhost is required. Redirects and HTTP proxies are disabled so tests cannot silently follow a URL to production. TLS certificate validation remains enabled. Localhost checks requiring production host headers or private-CA HTTPS are not yet supported.

Authenticated archives are checksum-verified during upload; paths, duplicate entries, links and special files are rejected before extraction. Compose services are created, volume contents installed, and services started. The test waits up to three minutes for running containers, Docker healthchecks where defined, and declared HTTP responses.

A passing result verifies **only the selected Compose scope** for that exact backup. It does not verify DNS, host configuration, unselected workloads or external services. A service without its own Docker healthcheck is checked only for running state; add application checks for meaningful coverage.

Recovery workloads remain on the target after success or failure, for inspection. Disposable VPS creation and teardown are operator-managed. A repeat test requires a fresh empty target; ReForge will not erase an existing target.

## Scheduling and Telegram

The backup dialog optionally enables a daily 03:00 schedule in REFORGE_TIMEZONE (Europe/Moscow by default). Enabling it explicitly authorizes the same service downtime on daily runs. It runs once per local calendar date, catches up after that day's scheduled time on restart, and waits if another job is active. Failed scheduled runs are not automatically repeated that day. Disable a schedule from the server details.

Telegram is opt-in through TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID. Start the bot or add it to the configured chat first. Notifications report job ids and status; delivery failures are recorded without changing the operation result.

Only one control-plane process may manage a given registry. Operations run serially, jobs and events survive restart, and interrupted jobs become failed/unknown instead of being replayed. Graceful shutdown waits for active operations; forced termination cannot guarantee source cleanup or restart.

## Docker

Set SSH_DIRECTORY in .env to an existing directory, then run docker compose up --build -d. Keys and known_hosts are mounted read-only at /home/node/.ssh. When registering a server, use its container key path. The node user (uid 1000) needs read access to those files, while OpenSSH still requires restrictive key permissions. Verify ownership before running.

## Validation status

Automated Node and Python tests cover configuration, authentication, registry persistence, concurrency, daily scheduling, encryption/authentication, signing and unsafe recovery refusal. The web UI is checked locally.

Real source-VPS backup → separate target restore, package installation, S3/SFTP live transfers and Telegram delivery require operator-provided infrastructure and credentials. Until that integration run passes, treat this as an initial implementation, not a production recovery guarantee.

## Manual server status

Open a verified SSH key profile and select «Обновить состояние». The check runs a dedicated read-only Python 3 worker as the SSH user, over the stored host key pin. It reads Linux uptime, available and total memory, available and total space on the root filesystem, load averages for 1, 5 and 15 minutes, and the states of a fixed list of systemd services. An absent or unreadable value appears as unknown. A failed check leaves the last successful snapshot and its local timestamp visible, marked stale.

Checks run only on request. One check runs per profile and at most four run at once per ReForge process. The SSH operation times out after 12 seconds and limits combined output to 4 KiB. The profile needs a private key usable without an interactive passphrase prompt. The monitored host must run Linux with Python 3. Service states are available on systemd hosts. The stage was checked with Linux Chromium and a loopback SSH fixture. A native Windows run remains outstanding.
