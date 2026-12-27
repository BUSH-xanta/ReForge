import { randomBytes } from 'node:crypto';
import { appendFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import ssh2 from 'ssh2';

import { commandFor } from '../../src/ssh.js';

const statusCommand = commandFor(readFileSync('src/remote/status.py', 'utf8'), {}, { privileged: false });
const { Server, utils } = ssh2;
const keys = () => utils.generateKeyPairSync("ed25519").private;
const dir = process.argv[2];
const keyFile = join(dir, 'test SSH key.pem');
const key = keys();
writeFileSync(keyFile, key, { mode: 0o600 });
const authorized = utils.parseKey(key);
if (authorized instanceof Error) throw authorized;
const password = randomBytes(24).toString('hex');
const remoteHome = join(dir, 'ssh fake home');
const remoteKeys = join(remoteHome, '.ssh', 'authorized_keys');
mkdirSync(join(remoteHome, '.ssh'), { recursive: true, mode: 0o700 });
writeFileSync(remoteKeys, utils.generateKeyPairSync('ed25519').public + '\n', { mode: 0o600 });
let mode = 'normal';
let attempts = 0;
let openedChannels = 0;
function server(hostKey) {
  return new Server({ hostKeys: [hostKey] }, client => {
    client.on('error', () => {});
    client.on('authentication', context => {
      if (context.method === 'none') return context.reject(['password', 'publickey']);
      attempts++;
      if (context.username === 'operator' && context.method === 'password' && context.password === password) return context.accept();
      if (mode === 'reject-key' && context.method === 'publickey') {
        const independent = '# independent owner edit during failed login\n';
        if (!readFileSync(remoteKeys, 'utf8').includes(independent)) appendFileSync(remoteKeys, independent);
      }
      const installed = mode === 'reject-key' ? [] : readFileSync(remoteKeys, 'utf8').trim().split('\n').map(line => utils.parseKey(line));
      if (context.username === 'operator' && context.method === 'publickey' &&
          [authorized, ...installed].some(key => !(key instanceof Error) && context.key.data.equals(key.getPublicSSH()) &&
            (!context.signature || key.verify(context.blob, context.signature, context.hashAlgo) === true))) {
        return context.accept();
      }
      context.reject(['password', 'publickey']);
    });
    client.on('session', (accept) => {
      openedChannels++;
      accept().on('exec', (start, reject, { command }) => {
        if (mode.startsWith('status-')) {
          if (command !== statusCommand) return reject();
          const stream = start();
          if (mode === 'status-timeout') return;
          if (mode === 'status-live') {
            const child = spawn('python3', ['src/remote/status.py'], { stdio: ['ignore', 'pipe', 'ignore'] });
            child.stdout.on('data', chunk => stream.write(chunk));
            child.on('error', () => { stream.exit(1); stream.end(); });
            child.on('close', code => { stream.exit(code); stream.end(); });
            return;
          }
          const response = mode === 'status-malformed' ? '{"uptimeSeconds":"SECRET_STDERR"}' :
            mode === 'status-oversize' ? 'x'.repeat(5000) :
              JSON.stringify({ uptimeSeconds: 3601, memory: { total: 1073741824 }, load: [0.25, 0.5, 1] });
          setTimeout(() => {
            stream.stderr.write('SECRET_STDERR');
            stream.write(response);
            stream.exit(0);
            stream.end();
          }, mode === 'status-delay' ? 700 : 0);
          return;
        }
        const encoded = command.match(/' '([A-Za-z0-9+/=]+)' "\$SSH_CONNECTION"$/)?.[1];
        if (!encoded) return reject();
        const stream = start();
        const child = spawn('python3', ['src/remote/authorized-key.py', encoded], {
          env: { ...process.env, HOME: remoteHome }, stdio: ['ignore', 'pipe', 'ignore']
        });
        child.on('error', () => { stream.exit(1); stream.end(); });
        child.stdout.on('data', chunk => { if (mode !== 'interrupt') stream.write(chunk); });
        child.on('close', code => {
          if (mode === 'interrupt') return client.end();
          stream.exit(code);
          stream.end();
        });
      });
    });
  });
}
let hostKey = keys();
let previousHostKey = hostKey;
let ssh = server(hostKey);
ssh.listen(0, '127.0.0.1');
await once(ssh, 'listening');
const port = ssh.address().port;
console.log(JSON.stringify({ port, keyFile, password }));
process.stdin.setEncoding('utf8');
for await (const data of process.stdin) {
  if (['reject-key', 'interrupt', 'normal'].includes(data.trim()) || data.trim().startsWith('status-')) mode = data.trim();
  if (['rotate', 'restore-host-key'].includes(data.trim())) {
    const closing = once(ssh, 'close');
    ssh.close();
    await closing;
    if (data.trim() === 'rotate') {
      previousHostKey = hostKey;
      hostKey = keys();
    } else hostKey = previousHostKey;
    ssh = server(hostKey);
    ssh.listen(port, '127.0.0.1');
    await once(ssh, 'listening');
  }
  console.log(JSON.stringify({ attempts, openedChannels }));
}
