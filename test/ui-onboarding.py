"""Browser smoke against npm start and a synthetic loopback SSH server."""
import json
import os
import pathlib
import secrets
import shutil
import socket
import stat
import subprocess
import tempfile
import time
import urllib.request

from playwright.sync_api import expect, sync_playwright

with tempfile.TemporaryDirectory(prefix="reforge-onboarding-") as folder:
    root = pathlib.Path(folder)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    token = secrets.token_hex(32)
    env = dict(os.environ, REFORGE_TOKEN=token, REFORGE_BACKUP_KEY=secrets.token_hex(32),
               REFORGE_HOST="127.0.0.1", REFORGE_PORT=str(port), REFORGE_DATA_DIR=str(root / "data"),
               REFORGE_STORAGE="local", TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID="")
    fixture = subprocess.Popen(["node", "scripts/fixtures/onboarding-ssh.js", folder],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    with (root / "app.log").open("wb") as log:
        app = subprocess.Popen(["node", "src/main.js"], env=env, stdout=log, stderr=log)
        try:
            ssh = json.loads(fixture.stdout.readline())
            for _ in range(100):
                try:
                    urllib.request.urlopen(base + "/healthz", timeout=0.5).close()
                    break
                except OSError:
                    if app.poll() is not None:
                        raise RuntimeError("ReForge startup failed")
                    time.sleep(0.05)
            else:
                raise RuntimeError("ReForge did not start")

            def receipt(command="state"):
                fixture.stdin.write(command + "\n")
                fixture.stdin.flush()
                return json.loads(fixture.stdout.readline())

            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN") or shutil.which("chromium"))
                page = browser.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(base)
                page.locator("#owner-token").fill(token)
                page.locator("#login-form button").click()
                dialog = page.locator("#modal")
                alert = dialog.locator("[role=alert]")

                def phase_one(mode, ssh_port=ssh["port"]):
                    page.locator("#add-server").click()
                    dialog.get_by_label("Название").fill("Локальный стенд " + mode)
                    dialog.get_by_label("IP-адрес или имя узла").fill("127.0.0.1")
                    dialog.get_by_label("Пользователь SSH").fill("operator")
                    dialog.get_by_label("Порт SSH").fill(str(ssh_port))
                    dialog.get_by_label("Способ входа").select_option(mode)
                    if mode == "key":
                        dialog.get_by_label("Абсолютный путь", exact=False).fill(ssh["keyFile"])
                    dialog.get_by_role("button", name="Получить отпечаток").click()

                def fingerprint():
                    expect(dialog.locator("#modal-heading")).to_contain_text("2 из 3")
                    return dialog.locator("pre").inner_text()

                def verify(pin, password=None):
                    dialog.get_by_label("Подтверждённый отпечаток").fill(pin)
                    if password is not None:
                        dialog.get_by_label("Пароль SSH").fill(password)
                    dialog.get_by_role("button", name="Проверить соединение").click()

                def servers():
                    response = page.request.get(base + "/api/state", headers={"Authorization": "Bearer " + token})
                    state = response.json()
                    assert state["jobs"] == []
                    return state["servers"]

                phase_one("password")
                pin = fingerprint()
                assert receipt()["attempts"] == 0
                verify("SHA256:" + "A" * 43, ssh["password"])
                expect(alert).to_contain_text("Отпечаток не совпадает")
                assert receipt()["attempts"] == 0
                before = receipt("rotate")
                verify(pin, ssh["password"])
                expect(alert).to_contain_text("Отпечаток узла изменился")
                assert receipt() == before
                assert not servers()
                dialog.get_by_role("button", name="Отмена").click()
                phase_one("password")
                pin = fingerprint()
                verify(pin, "wrong-synthetic-password")
                expect(alert).to_contain_text("SSH не принял учётные данные")
                expect(dialog.get_by_label("Пароль SSH")).to_have_value("")
                assert not servers()
                verify(pin, ssh["password"])
                expect(dialog.locator("#modal-heading")).to_contain_text("3 из 3")
                dialog.get_by_role("button", name="Отмена").click()
                assert not servers()
                phase_one("password")
                verify(fingerprint(), ssh["password"])
                dialog.get_by_role("button", name="Сохранить профиль").click()
                expect(dialog).not_to_be_visible()
                assert len(servers()) == 1 and servers()[0]["authMode"] == "password"
                assert "keyPath" not in servers()[0]
                phase_one("key")
                verify(fingerprint())
                dialog.get_by_role("button", name="Сохранить профиль").click()
                expect(dialog).not_to_be_visible()
                assert len(servers()) == 2 and servers()[0]["authMode"] == "key"
                if os.environ.get("REFORGE_STAGE03"):
                    password_profile = next(s for s in servers() if s["authMode"] == "password")
                    endpoint = base + "/api/servers/" + password_profile["id"]
                    headers = {"Authorization": "Bearer " + token}
                    def post(path, data):
                        return page.request.post(endpoint + "/" + path, headers=headers, data=data)
                    assert post("deploy", {"confirm": password_profile["name"]}).status == 410
                    for action in ("discover", "backup", "recover", "schedule"):
                        refused = post(action, {"enabled": True})
                        assert refused.status == 409 and "SSH-ключ" in refused.json()["error"]
                    assert post("schedule", {"enabled": False}).json()["enabled"] is False
                    remote_keys = root / "ssh fake home" / ".ssh" / "authorized_keys"
                    before_keys = remote_keys.read_bytes()
                    page.locator("[data-action=detail][data-id='" + password_profile["id"] + "']").click()
                    expect(dialog.get_by_text("DEPLOY", exact=False)).to_have_count(0)
                    expect(dialog.get_by_role("button", name="DISCOVER")).to_be_disabled()
                    dialog.get_by_role("button", name="Настроить SSH-ключ").click()
                    expect(dialog.get_by_role("heading")).to_contain_text("Установить открытый")
                    dialog.get_by_role("button", name="Отмена").click()
                    assert remote_keys.read_bytes() == before_keys

                    def current():
                        return next(s for s in servers() if s["id"] == password_profile["id"])
                    def confirm(plan, password=ssh["password"]):
                        return post("key-setup/confirm", {"ticket": plan["ticket"], "password": password})
                    plan = post("key-setup/plan", {}).json()
                    before_rotation = receipt("rotate")
                    assert confirm(plan).status == 409
                    assert receipt("restore-host-key") == before_rotation
                    wrong = confirm(plan, "wrong-synthetic-password")
                    assert wrong.status == 422, (wrong.status, wrong.text())
                    assert current()["authMode"] == "password"
                    assert remote_keys.read_bytes() == before_keys
                    channels_before = receipt("reject-key")["openedChannels"]
                    assert confirm(plan).status == 409
                    details = current()["keySetup"]
                    assert details["status"] == "key_login_failed" and details["changes"] == 1
                    assert current()["authMode"] == "password"
                    line = b"\n" + plan["publicKey"].encode() + b"\n"
                    unrelated = b"# independent owner edit during failed login\n"
                    assert details["publicKey"] == plan["publicKey"] and details["fingerprint"] == plan["fingerprint"]
                    assert remote_keys.read_bytes() == before_keys + line + unrelated
                    assert receipt()["openedChannels"] == channels_before + 1
                    # The fixture owner removes the dedicated line through its trusted local channel.
                    remote_keys.write_bytes(before_keys + unrelated)
                    receipt("interrupt")
                    assert confirm(plan).status == 502
                    assert current()["authMode"] == "password"
                    assert current()["keySetup"]["status"] == "unknown"
                    assert current()["keySetup"]["changes"] is None
                    after_interrupt = remote_keys.read_bytes()
                    assert after_interrupt == before_keys + unrelated + line
                    receipt("normal")
                    page.locator("[data-action=detail][data-id='" + password_profile["id"] + "']").click()
                    dialog.get_by_role("button", name="Настроить SSH-ключ").click()
                    expect(dialog.get_by_role("heading")).to_contain_text("Установить открытый")
                    expect(dialog.locator("#key-setup-result")).to_contain_text("Ключ мог остаться")
                    expect(dialog.locator("#key-setup-result")).to_contain_text("неизвестно")
                    expect(dialog.locator("pre.public-key").first).to_contain_text(plan["publicKey"])
                    dialog.get_by_label("Пароль SSH").fill(ssh["password"])
                    dialog.get_by_role("button", name="Подтвердить установку открытого ключа").click()
                    expect(dialog).not_to_be_visible()
                    assert current()["authMode"] == "key"
                    assert current()["keySetup"]["changes"] == 0
                    assert remote_keys.read_bytes() == after_interrupt
                    legacy = page.request.post(base + "/api/servers", headers=headers, data={
                        "name": "Legacy", "host": "127.0.0.1", "user": "operator", "keyPath": ssh["keyFile"]
                    }).json()
                    legacy_url = base + "/api/servers/" + legacy["id"]
                    assert page.request.post(legacy_url + "/key-setup/plan", headers=headers, data={}).status == 409
                    assert page.request.post(legacy_url + "/deploy", headers=headers, data={}).status == 410
                    page.reload()
                    expect(page.get_by_text("Профиль без проверки SSH")).to_be_visible()

                if os.environ.get("REFORGE_STAGE05"):
                    profiles = servers()
                    key_profile = next(s for s in profiles if s["authMode"] == "key")
                    password_profile = next(s for s in profiles if s["authMode"] == "password")
                    headers = {"Authorization": "Bearer " + token}
                    api_root = base + "/api/servers"
                    url = api_root + "/" + key_profile["id"] + "/status"
                    initial = receipt("status-live")
                    assert page.request.post(url, data={}).status == 401
                    assert page.request.post(url, headers=dict(headers, Origin="http://other.invalid"), data={}).status == 403
                    for payload in ({"action": "status"}, {"command": "whoami"}, [], None):
                        response = page.request.post(url, headers=dict(headers, **{"Content-Type": "application/json"}),
                                                     data=json.dumps(payload))
                        assert response.status == 400
                    assert page.request.post(url + "?action=discover", headers=headers, data={}).status == 400
                    assert page.request.post(api_root + "/" + password_profile["id"] + "/status", headers=headers, data={}).status == 409
                    legacy = page.request.post(api_root, headers=headers, data={
                        "name": "Legacy status", "host": "127.0.0.1", "keyPath": ssh["keyFile"],
                        "port": ssh["port"], "user": "operator"
                    }).json()
                    assert page.request.post(api_root + "/" + legacy["id"] + "/status", headers=headers, data={}).status == 409
                    assert receipt() == initial
                    page.reload()
                    page.locator("[data-action=detail][data-id='" + key_profile["id"] + "']").click()
                    monitor = dialog.locator("#server-monitoring")
                    expect(monitor).to_contain_text("Состояние ещё не проверялось")
                    expect(monitor.get_by_role("button", name="Обновить состояние")).to_be_visible()
                    monitor.get_by_role("button", name="Обновить состояние").click()
                    expect(monitor).to_contain_text("Последняя успешная проверка", timeout=15000)
                    assert receipt()["openedChannels"] == initial["openedChannels"] + 1

                    paused = receipt("status-delay")
                    monitor.get_by_role("button", name="Обновить состояние").click()
                    expect(monitor.get_by_role("button", name="Проверяем…")).to_be_disabled()
                    assert page.request.post(url, headers=headers, data={}).status == 409
                    expect(monitor).to_contain_text("1 ч 0 мин 1 с")
                    expect(monitor).to_contain_text("Неизвестно")
                    assert receipt()["openedChannels"] == paused["openedChannels"] + 1
                    saved = next(s for s in servers() if s["id"] == key_profile["id"])["monitoring"]
                    for mode, code in (("status-malformed", 502), ("status-oversize", 502), ("status-timeout", 504)):
                        receipt(mode)
                        response = page.request.post(url, headers=headers, data={}, timeout=16000)
                        assert response.status == code, response.text()
                        assert "SECRET_STDERR" not in response.text()
                        stale = next(s for s in servers() if s["id"] == key_profile["id"])["monitoring"]
                        assert stale["checkedAt"] == saved["checkedAt"] and stale["metrics"] == saved["metrics"] and stale["error"]
                    before_rotation = receipt("rotate")
                    monitor.get_by_role("button", name="Обновить состояние").click()
                    expect(monitor).to_contain_text("Данные устарели")
                    expect(monitor).to_contain_text("Отпечаток SSH-узла изменился")
                    expect(monitor).to_contain_text("1 ч 0 мин 1 с")
                    assert receipt("restore-host-key") == before_rotation
                    dialog.get_by_role("button", name="Закрыть").click()
                    assert "SECRET_STDERR" not in json.dumps(servers())

                # The same endpoint proposing a different key must fail before any authentication.
                before = receipt("rotate")
                phase_one("password")
                expect(alert).to_contain_text("отличается от ранее сохранённого")
                assert receipt() == before
                dialog.get_by_role("button", name="Отмена").click()
                phase_one("password", port)  # HTTP listener cannot complete an SSH handshake.
                expect(alert).to_contain_text("Не удалось связаться с SSH", timeout=15000)
                assert len(servers()) == (2 + bool(os.environ.get("REFORGE_STAGE03")) + bool(os.environ.get("REFORGE_STAGE05")))
                assert not errors, errors
                browser.close()
            if not (os.environ.get("REFORGE_STAGE03") or os.environ.get("REFORGE_STAGE05")):
                assert receipt()["openedChannels"] == 0
            files = [*root.joinpath("data").rglob("*"), root / "app.log"]
            assert len(list(root.joinpath("data", "host-keys").iterdir())) == 2
            for file in files:
                if file.is_file():
                    blob = file.read_bytes()
                    for forbidden in (ssh["password"], "wrong-synthetic-password", token, "SECRET_STDERR"):
                        assert forbidden.encode() not in blob, file
                    if file.is_relative_to(root / "data" / "managed-keys"):
                        assert stat.S_IMODE(file.stat().st_mode) == 0o600
                        assert stat.S_IMODE(file.parent.stat().st_mode) == 0o700
                    else:
                        assert b"PRIVATE KEY" not in blob, file
            print("PASS: browser onboarding, cancellation, credentials, host mismatch, connection failure, secret scan")
            if os.environ.get("REFORGE_STAGE03"):
                print("PASS: Deploy blocked, legacy labels, canceled installation, independent edit preserved, no rollback session, interrupted write, idempotent retry, verified key, password-operation guards")
            if os.environ.get("REFORGE_STAGE05"):
                print("PASS: status-only UI, API guards, bounds on output and time, double refresh, SSH pin, last good")
        finally:
            app.terminate()
            fixture.terminate()
            app.wait(timeout=10)
            fixture.wait(timeout=10)
