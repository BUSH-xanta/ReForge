import { createHash, randomUUID } from 'node:crypto';
import { execFile } from 'node:child_process';
import { mkdir, mkdtemp, readFile, writeFile, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { promisify } from 'node:util';
import ssh2 from 'ssh2';
import { connect } from './onboarding.js';
import { commandFor } from './ssh.js';
import { InputError } from './validation.js';

const execute = promisify(execFile);
const aclScript = `
$ErrorActionPreference = 'Stop'
$p = $env:REFORGE_KEY_ACL_PATH
$id = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$acl = [System.Security.AccessControl.DirectorySecurity]::new()
$acl.SetOwner($id)
$acl.SetAccessRuleProtection($true, $false)
$rule = [System.Security.AccessControl.FileSystemAccessRule]::new($id, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
$acl.AddAccessRule($rule)
Set-Acl -LiteralPath $p -AclObject $acl
$actual = Get-Acl -LiteralPath $p
$rules = @($actual.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]))
if (!$actual.AreAccessRulesProtected -or $actual.GetOwner([System.Security.Principal.SecurityIdentifier]) -ne $id -or
    $rules.Count -ne 1 -or $rules[0].IdentityReference -ne $id) { throw 'ACL verification failed' }
`;

async function newKey(dataDir, id) {
  const root = join(dataDir, 'managed-keys');
  await mkdir(root, { recursive: true, mode: 0o700 });
  const folder = await mkdtemp(join(root, id + '-'));
  try {
    if (process.platform === 'win32') {
      if (!/^[A-Za-z]:[\\/]/.test(folder)) throw new Error();
      await execute('powershell.exe', ['-NoProfile', '-NonInteractive', '-EncodedCommand',
        Buffer.from(aclScript, 'utf16le').toString('base64')], {
        env: { ...process.env, REFORGE_KEY_ACL_PATH: folder }, windowsHide: true, timeout: 10_000
      });
    }
    const pair = ssh2.utils.generateKeyPairSync('ed25519');
    const keyPath = join(folder, 'id_ed25519');
    await writeFile(keyPath, pair.private, { flag: 'wx', mode: 0o600 });
    return keyPath;
  } catch {
    await rm(folder, { recursive: true, force: true });
    throw new InputError('Не удалось создать ключ в защищённой локальной папке.', 500);
  }
}

function publicIdentity(privateKey, id) {
  const parsed = ssh2.utils.parseKey(privateKey);
  if (parsed instanceof Error || parsed.type !== 'ssh-ed25519') throw new InputError('Локальный ключ недоступен.', 409);
  const blob = parsed.getPublicSSH();
  return {
    line: 'ssh-ed25519 ' + blob.toString('base64') + ' reforge-' + id,
    fingerprint: 'SHA256:' + createHash('sha256').update(blob).digest('base64').replace(/=+$/, '')
  };
}

function runKeyCommand(client, source, payload) {
  return new Promise((resolve, reject) => {
    const error = () => reject(new Error('Изменение authorized_keys не подтверждено.'));
    client.exec(commandFor(source, payload, { privileged: false }), (err, stream) => {
      if (err) return error();
      let output = '';
      stream.stderr.resume();
      stream.on('data', chunk => {
        output += chunk;
        if (output.length > 2048) { error(); stream.close(); }
      }).on('error', error).on('close', code => {
        if (code !== 0) return error();
        try { resolve(JSON.parse(output)); }
        catch { error(); }
      });
      stream.end();
    });
  });
}

export function keyUpgradeFor(store, dataDir) {
  const active = new Set();
  const plans = new Map();
  function get(id) {
    const server = store.get('servers', id);
    if (!server || server.authMode !== 'password' || !server.fingerprint || !server.knownHostsPath) {
      throw new InputError('Нужен проверенный парольный профиль с сохранённым ключом узла.', 409);
    }
    return server;
  }
  async function exclusive(id, task) {
    if (active.has(id) || active.size >= 8) throw new InputError('Настройка ключа уже выполняется. Повторите позже.', 409);
    active.add(id);
    try { return await task(); }
    finally { active.delete(id); }
  }
  return {
    plan(id) {
      return exclusive(id, async () => {
        const server = get(id);
        const keyPath = server.keySetup?.keyPath || await newKey(dataDir, id);
        const key = await readFile(keyPath);
        try {
          const { line: publicKey, fingerprint } = publicIdentity(key, id);
          if (server.keySetup && server.keySetup.fingerprint !== fingerprint) {
            throw new InputError('Локальный SSH-ключ изменился. Повторная установка заблокирована.', 409);
          }
          const ticket = randomUUID();
          const changes = server.keySetup ? (server.keySetup.changes ?? null) : 0;
          const keySetup = { ...server.keySetup, keyPath, fingerprint, publicKey, changes,
            status: server.keySetup?.status || 'planned' };
          store.put('servers', { ...server, keySetup });
          plans.set(id, { ticket, expires: Date.now() + 120_000 });
          return { ticket, fingerprint, publicKey, changes, hostFingerprint: server.fingerprint, status: keySetup.status };
        } finally { key.fill(0); }
      });
    },
    cancel(id, { ticket }) {
      if (plans.get(id)?.ticket === ticket) plans.delete(id);
      return {};
    },
    confirm(id, { ticket, password }) {
      return exclusive(id, async () => {
        const server = get(id);
        const plan = plans.get(id);
        if (!plan || plan.ticket !== ticket || plan.expires < Date.now()) throw new InputError('Откройте план повторно.', 409);
        if (typeof password !== 'string' || !password || password.length > 1024) throw new InputError('Введите пароль SSH.');
        const source = await readFile(new URL('./remote/authorized-key.py', import.meta.url), 'utf8');
        const privateKey = await readFile(server.keySetup.keyPath);
        const update = (status, changes, extra = {}) => store.put('servers', {
          ...server, ...extra, keySetup: { ...server.keySetup, status, changes }
        });
        const signal = new AbortController().signal;
        try {
          const { line, fingerprint } = publicIdentity(privateKey, id);
          if (fingerprint !== server.keySetup.fingerprint) throw new InputError('Локальный SSH-ключ изменился.', 409);
          const result = await connect(server, server.fingerprint, { password }, signal, client => {
            update('unknown', null);
            return runKeyCommand(client, source, { action: 'add', line });
          });
          if (result.added !== 0 && result.added !== 1) throw new Error('SSH response does not confirm the change count');
          update('verifying', result.added);
          try {
            await connect(server, server.fingerprint, { privateKey }, signal);
          } catch {
            update('key_login_failed', result.added);
            throw new InputError('Вход по ключу не прошёл. Ключ мог остаться в authorized_keys. Парольный профиль сохранён.', 409);
          }
          plans.delete(id);
          return update('verified', result.added, { authMode: 'key', keyPath: server.keySetup.keyPath });
        } catch (error) {
          if (error.status) throw error;
          throw new InputError('Изменение authorized_keys не подтверждено. Ключ мог остаться. Парольный профиль сохранён.', 502);
        } finally { privateKey.fill(0); }
      });
    }
  };
}
