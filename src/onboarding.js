import { createHash, randomUUID } from 'node:crypto';
import { constants, mkdirSync, writeFileSync, unlinkSync } from 'node:fs';
import { open } from 'node:fs/promises';
import { join } from 'node:path';
import ssh2 from 'ssh2';
import { InputError, validateServer } from './validation.js';

const { Client } = ssh2;
const fingerprintPattern = /^SHA256:[A-Za-z0-9+/]{43}$/;
const receiptLifetime = 120_000;
const keyLimit = 128 * 1024;

export async function readPrivateKey(path) {
  if (process.platform === 'win32' && !/^[A-Za-z]:[\\/]/.test(path)) {
    throw new InputError('Укажите путь к ключу на локальном диске Windows.');
  }
  try {
    const handle = await open(path, constants.O_RDONLY | (constants.O_NONBLOCK ?? 0));
    try {
      const info = await handle.stat();
      if (!info.isFile() || info.size < 1 || info.size > keyLimit) throw new Error();
      const buffer = Buffer.alloc(keyLimit + 1);
      const { bytesRead } = await handle.read(buffer);
      if (bytesRead !== info.size) throw new Error();
      return buffer.subarray(0, bytesRead);
    } finally { await handle.close(); }
  } catch {
    throw new InputError('Не удалось прочитать файл SSH-ключа.');
  }
}

export function connect(server, expected, authentication, signal, onReady) {
  return new Promise((resolve, reject) => {
    const client = new Client();
    let observed;
    let mismatch = false;
    let settled = false;
    let authenticated = false;
    const finish = (error, result) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      signal.removeEventListener('abort', abort);
      client.destroy();
      if (error) reject(error);
      else resolve(result);
    };
    const abort = () => finish(new InputError('Проверка отменена.'));
    const failure = () => {
      if (authenticated) return finish(new Error('SSH закрыт после входа.'));
      if (!expected && observed) return finish(null, observed);
      if (mismatch) return finish(new InputError('Отпечаток узла изменился. Соединение заблокировано.', 409));
      if (!observed) return finish(new InputError('Не удалось связаться с SSH. Проверьте адрес и порт.', 502));
      finish(new InputError('SSH не принял учётные данные. Проверьте логин и способ входа.', 422));
    };
    const timer = setTimeout(() => finish(new InputError('Истекло время ожидания SSH.', 504)), 12_000);
    signal.addEventListener('abort', abort, { once: true });
    client.on('error', failure).on('close', failure).on('ready', () => {
      authenticated = true;
      if (!onReady) return finish(null, observed);
      Promise.resolve().then(() => onReady(client)).then(result => finish(null, result), error => finish(error));
    });
    if (signal.aborted) return abort();
    try {
      client.connect({
        host: server.host, port: server.port, username: server.user,
        ...authentication,
        readyTimeout: 10_000,
        hostVerifier(key) {
          const type = key.subarray(4, 4 + key.readUInt32BE(0)).toString('ascii');
          if (!/^[a-z0-9@._+-]+$/i.test(type)) return false;
          const fingerprint = 'SHA256:' + createHash('sha256').update(key).digest('base64').replace(/=+$/, '');
          observed = { type, key: key.toString('base64'), fingerprint };
          mismatch = Boolean(expected && expected !== fingerprint);
          return Boolean(expected && !mismatch);
        }
      });
    } catch {
      finish(new InputError('SSH-ключ не читается. Проверьте формат ключа и пароль ключа.', 422));
    }
  });
}

export function onboardingFor(store, dataDir) {
  const verified = new Map();
  let pending = 0;
  function profile(body) {
    if (!['password', 'key'].includes(body.authMode)) throw new InputError('Выберите способ входа.');
    const target = validateServer(body, { keyRequired: body.authMode === 'key' });
    return { ...target, authMode: body.authMode };
  }
  function enforceKnown(target, fingerprint) {
    const previous = store.list('servers').find(server =>
      server.fingerprint && server.host.toLowerCase() === target.host.toLowerCase() && server.port === target.port);
    if (previous && previous.fingerprint !== fingerprint) {
      throw new InputError('Отпечаток отличается от ранее сохранённого. Соединение заблокировано.', 409);
    }
  }
  async function check(task) {
    if (pending >= 8) throw new InputError('Слишком много проверок SSH. Повторите позже.', 429);
    pending++;
    try { return await task(); }
    finally { pending--; }
  }
  function prune() {
    for (const [id, record] of verified) if (record.expires <= Date.now()) verified.delete(id);
  }
  return {
    async probe(body, signal) {
      const target = profile(body);
      const hostKey = await check(() => connect(target, null, {}, signal));
      enforceKnown(target, hostKey.fingerprint);
      return { fingerprint: hostKey.fingerprint };
    },
    async verify(body, signal) {
      const target = profile(body);
      if (typeof body.fingerprint !== 'string' || !fingerprintPattern.test(body.fingerprint)) {
        throw new InputError('Введите подтверждённый отпечаток SHA256 целиком.');
      }
      enforceKnown(target, body.fingerprint);
      if (target.authMode === 'password' && (typeof body.password !== 'string' || !body.password || body.password.length > 1024)) {
        throw new InputError('Введите пароль SSH (до 1024 символов).');
      }
      if (target.authMode === 'key' && body.passphrase !== undefined &&
        (typeof body.passphrase !== 'string' || body.passphrase.length > 1024)) {
        throw new InputError('Пароль ключа должен содержать до 1024 символов.');
      }
      const hostKey = await check(async () => {
        if (target.authMode === 'password') return connect(target, body.fingerprint, { password: body.password }, signal);
        const privateKey = await readPrivateKey(target.keyPath);
        try { return await connect(target, body.fingerprint, { privateKey, passphrase: body.passphrase }, signal); }
        finally { privateKey.fill(0); }
      });
      prune();
      if (verified.size >= 100) throw new InputError('Слишком много ожидающих профилей. Повторите позже.', 429);
      const ticket = randomUUID();
      verified.set(ticket, { target, hostKey, expires: Date.now() + receiptLifetime });
      return { ticket };
    },
    cancel({ ticket }) { verified.delete(ticket); },
    save({ ticket }) {
      prune();
      const record = verified.get(ticket);
      if (!record) throw new InputError('Срок проверки истёк. Подключитесь повторно.', 409);
      verified.delete(ticket);
      const { target, hostKey } = record;
      enforceKnown(target, hostKey.fingerprint);
      const id = randomUUID();
      const folder = join(dataDir, 'host-keys');
      const knownHostsPath = join(folder, id);
      mkdirSync(folder, { recursive: true, mode: 0o700 });
      writeFileSync(knownHostsPath, `reforge-${id} ${hostKey.type} ${hostKey.key}\n`, { mode: 0o600, flag: 'wx' });
      try {
        return store.put('servers', { ...target, id, fingerprint: hostKey.fingerprint,
          knownHostsPath, createdAt: new Date().toISOString(), inventory: null });
      } catch (error) {
        unlinkSync(knownHostsPath);
        throw error;
      }
    }
  };
}
