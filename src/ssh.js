import { gzipSync } from 'node:zlib';
import { createReadStream } from 'node:fs';
import { pipeline } from 'node:stream/promises';
import { spawn } from 'node:child_process';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
function spawnAuthenticated(server, args, options) {
  if (server.authMode === 'password') {
    throw new Error('Профиль сохранён без пароля. Для этой операции нужен профиль с SSH-ключом.');
  }
  return spawn('ssh', args, options);
}

export function sshArgs(server, interactive = false) {
  const hasPassword = Boolean(server.sessionPassword || (interactive && !server.keyPath));
  const options = [interactive ? '-t' : '-T', '-o', 'BatchMode=' + (hasPassword || interactive ? 'no' : 'yes'),
    '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ForwardAgent=no',
    '-o', 'ConnectTimeout=15', '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=3'];
  if (server.knownHostsPath) {
    // OpenSSH parses -o values a second time, even when passed as a single argv item.
    const path = server.knownHostsPath.replaceAll('\\', '/').replaceAll('"', '\\"');
    options.push('-o', 'UserKnownHostsFile="' + path + '"', '-o', 'GlobalKnownHostsFile=none', '-o', 'UpdateHostKeys=no', '-o', 'VerifyHostKeyDNS=no');
  }
  if (server.hostKeyAlias || server.knownHostsPath) options.push('-o', 'HostKeyAlias=' + (server.hostKeyAlias || 'reforge-' + server.id));
  if (!hasPassword && server.keyPath) options.push('-i', server.keyPath);
  if (hasPassword) options.push('-o', 'PreferredAuthentications=password', '-o', 'NumberOfPasswordPrompts=1');
  return [...options, '-p', String(server.port), '--', server.user + '@' + server.host];
}
export async function remoteSource() {
  const parts = await Promise.all(['deploy.py', 'snapshot.py', 'recovery.py', 'worker.py'].map(file => readFile(fileURLToPath(new URL('./remote/' + file, import.meta.url)), 'utf8')));
  return parts.join('\n').replace(/^\uFEFF/gm, '');
}
export function commandFor(source, payload, { privileged = true } = {}) {
  const code = gzipSync(Buffer.from(source)).toString('base64');
  const args = Buffer.from(JSON.stringify(payload)).toString('base64');
  // Base64 uses no shell metacharacters; remote command contains only fixed code and encoded data.
  return `${privileged ? 'sudo -n ' : ''}python3 -c 'import base64,zlib;exec(compile(zlib.decompress(base64.b64decode("${code}"),31),"<reforge>","exec"))' '${args}' "$SSH_CONNECTION"`;
}
export async function runRemote(server, payload, options = {}) {
  const management = ['status', 'journal', 'files', 'workload'].includes(payload.action);
  const source = management ? await readFile(new URL('./remote/manage.py', import.meta.url), 'utf8') : await remoteSource();
  // File contents and operation arguments travel over stdin for management actions.
  const command = commandFor(source, management ? {} : payload, { privileged: !management || payload.action === 'workload' });
  const child = await spawnAuthenticated(server, [...sshArgs(server), command], { stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true });
  const limit = options.limit || 8 * 1024 * 1024;
  const chunks = []; let size = 0; let stderr = '';
  const timer = setTimeout(() => child.kill(), options.timeout || 120_000);
  const done = new Promise((resolve, reject) => {
    child.on('error', reject);
    child.stdout.on('data', chunk => { size += chunk.length; if (size > limit) child.kill(); else chunks.push(chunk); });
    child.stderr.on('data', chunk => { stderr = (stderr + chunk.toString()).slice(-4000); });
    child.on('close', code => {
      clearTimeout(timer);
      if (code !== 0 || size > limit) reject(new Error(size > limit ? 'Remote output limit exceeded' : 'SSH: проверьте доступ, ключ хоста и права. ' + stderr.replace(/[\x00-\x09\x0b-\x1f\x7f]/g, '').slice(-1200)));
      else resolve(Buffer.concat(chunks));
    });
  });
  child.stdin.on('error', () => {});
  child.stdin.end(management ? JSON.stringify(payload) : undefined);
  const raw = await done;
  try { return JSON.parse(raw.toString()); } catch { throw new Error('Invalid response from remote worker'); }
}

export async function transferDownload(server, payload, consume) {
  const child = await spawnAuthenticated(server, [...sshArgs(server), commandFor(await remoteSource(), payload)], { stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true });
  let stderr = '';
  child.stderr.on('data', chunk => { stderr = (stderr + chunk.toString()).slice(-1200); });
  const timer = setTimeout(() => child.kill(), 1800000);
  const done = new Promise((resolve, reject) => {
    child.on('error', reject);
    child.on('close', code => code === 0 ? resolve() : reject(new Error('Snapshot transfer failed: ' + stderr)));
  });
  done.catch(() => {});
  child.stdin.end();
  try { await consume(child.stdout); await done; } catch (error) { child.kill(); throw error; } finally { clearTimeout(timer); }
}

export async function transferUpload(server, payload, source) {
  const child = await spawnAuthenticated(server, [...sshArgs(server), commandFor(await remoteSource(), payload)], { stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true });
  let stdout = '', stderr = '';
  child.stdout.on('data', chunk => { stdout += chunk.toString(); if (stdout.length > 1024 * 1024) child.kill(); });
  child.stderr.on('data', chunk => { stderr = (stderr + chunk.toString()).slice(-1200); });
  const timer = setTimeout(() => child.kill(), 1800000);
  const done = new Promise((resolve, reject) => {
    child.on('error', reject);
    child.on('close', code => {
      if (code !== 0) reject(new Error('Recovery failed: ' + stderr));
      else { try { resolve(JSON.parse(stdout)); } catch { reject(new Error('Invalid recovery evidence')); } }
    });
  });
  done.catch(() => {});
  try { await Promise.all([pipeline(createReadStream(source), child.stdin), done]); return await done; }
  catch (error) { child.kill(); throw error; } finally { clearTimeout(timer); }
}
