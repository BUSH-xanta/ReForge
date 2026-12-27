import { readFile } from 'node:fs/promises';
import { connect, readPrivateKey } from './onboarding.js';
import { commandFor } from './ssh.js';
import { InputError } from './validation.js';

const services = ['ssh', 'docker', 'nginx', 'ufw', 'fail2ban', 'postgresql', 'mysql', 'mariadb'];
const states = new Set(['active', 'inactive', 'failed', 'activating', 'deactivating', 'reloading', 'maintenance', 'refreshing']);
const metrics = ['uptimeSeconds', 'memory', 'disk', 'load', 'services'];
const limit = 4096;

function invalid() {
  return new InputError('Сервер вернул некорректные данные состояния.', 502);
}
function fields(value, keys) {
  if (!value || typeof value !== 'object' || Array.isArray(value) ||
      Object.keys(value).some(key => !keys.includes(key))) throw invalid();
}
function integer(value, max = Number.MAX_SAFE_INTEGER) {
  if (value == null) return null;
  if (!Number.isSafeInteger(value) || value < 0 || value > max) throw invalid();
  return value;
}
function capacity(value) {
  if (value == null) return { total: null, available: null };
  fields(value, ['total', 'available']);
  const total = integer(value.total);
  const available = integer(value.available, total ?? undefined);
  return { total, available };
}
export function parseStatus(text) {
  let value;
  try { value = JSON.parse(text); }
  catch { throw invalid(); }
  fields(value, metrics);
  if (!Object.keys(value).length) throw invalid();
  const load = value.load ?? null;
  if (load !== null && (!Array.isArray(load) || load.length !== 3 ||
      load.some(number => !Number.isFinite(number) || number < 0 || number > 1_000_000))) throw invalid();
  const units = value.services ?? {};
  fields(units, services);
  return {
    uptimeSeconds: integer(value.uptimeSeconds, 0xffffffff),
    memory: capacity(value.memory),
    disk: capacity(value.disk),
    load,
    services: Object.fromEntries(services.map(name => {
      const state = units[name] ?? null;
      if (state !== null && !states.has(state)) throw invalid();
      return [name, state];
    }))
  };
}
function readStatus(client, command) {
  return new Promise((resolve, reject) => {
    client.exec(command, (error, stream) => {
      if (error) return reject(invalid());

      const chunks = [];
      let bytes = 0;
      function count(chunk) {
        bytes += chunk.length;
        if (bytes <= limit) return true;
        reject(invalid());
        stream.close();
        return false;
      }
      stream.on('data', chunk => { if (count(chunk)) chunks.push(chunk); });
      stream.stderr.on('data', count);
      stream.on('error', () => reject(invalid()));
      stream.on('close', code => {
        if (code !== 0) return reject(invalid());
        try { resolve(parseStatus(Buffer.concat(chunks).toString('utf8'))); }
        catch (err) { reject(err); }
      });
      stream.end();
    });
  });
}
export function monitoringFor(store) {
  const inFlight = new Set();
  return async function refresh(server) {
    if (server.authMode !== 'key' || !server.keyPath || !server.knownHostsPath ||
        !/^SHA256:[A-Za-z0-9+/]{43}$/.test(server.fingerprint ?? '')) {
      throw new InputError('Для мониторинга нужен проверенный профиль с SSH-ключом и закреплённым отпечатком узла.', 409);
    }
    if (inFlight.has(server.id) || inFlight.size >= 4) {
      throw new InputError('Проверка уже выполняется или достигнут лимит проверок. Повторите позже.', 409);
    }
    inFlight.add(server.id);
    try {
      const source = await readFile(new URL('./remote/status.py', import.meta.url), 'utf8');
      const command = commandFor(source, {}, { privileged: false });
      const privateKey = await readPrivateKey(server.keyPath);
      let metrics;
      try {
        metrics = await connect(server, server.fingerprint, { privateKey }, new AbortController().signal,
          client => readStatus(client, command));
      } finally { privateKey.fill(0); }
      const checkedAt = new Date().toISOString();
      return store.put('monitoring', { id: server.id, checkedAt, metrics, error: null });
    } catch (error) {
      const message = ({
        409: 'Отпечаток SSH-узла изменился. Проверка заблокирована.',
        504: 'Истекло время ожидания проверки состояния.',
        422: 'Не удалось войти с сохранённым SSH-ключом.'
      })[error.status] ?? 'Не удалось получить состояние по SSH.';
      store.put('monitoring', { ...store.get('monitoring', server.id), id: server.id, error: message });
      throw new InputError(message, error.status === 504 ? 504 : error.status === 409 ? 409 : 502);
    } finally { inFlight.delete(server.id); }
  };
}
