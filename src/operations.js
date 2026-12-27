import { createReadStream } from 'node:fs';
import { createHash, randomUUID } from 'node:crypto';
import { mkdir, unlink, mkdtemp, rm, stat, rename } from 'node:fs/promises';
import { join } from 'node:path';
import { InputError, validateProjectPaths, validateHealthChecks } from './validation.js';
import { runRemote, transferDownload, transferUpload } from './ssh.js';
import { encryptStream, decryptFile } from './crypto.js';
export function operationsFor(store, config, storage = { put: async () => ({ type: 'local' }) }) {
  const backupDir = join(config.dataDir, 'backups');
  return {
    recover(server, body) {
      const backup = store.get('backups', body.backupId);
      if (!backup) throw new InputError('Backup not found', 404);
      if (server.id === backup.serverId) throw new InputError('Choose a separate recovery target');
      if (body.confirm !== server.name) throw new InputError('Type the target server name to confirm recovery');
      if (!backup.healthChecks?.length) throw new InputError('This snapshot has no application health checks; create a new backup with target-local checks');
      return async event => {
        const staging = await mkdtemp(join(config.dataDir, 'restore-'));
        try {
          const plain = join(staging, 'snapshot.tar');
          let encrypted = join(backupDir, backup.id + '.rfg');
          let retrieved = false;
          try { await stat(encrypted); }
          catch (error) {
            if (error.code !== 'ENOENT') throw error;
            event('Retrieving encrypted snapshot from external storage');
            if (!storage.get) throw new Error('Local snapshot is missing and external storage is not configured');
            await mkdir(backupDir, { recursive: true, mode: 0o700 });
            encrypted = join(staging, 'retrieved.rfg');
            await storage.get(backup.id, encrypted, backup.storage);
            retrieved = true;
          }
          event('Authenticating and decrypting snapshot before contacting target');
          await decryptFile(encrypted, plain, config.key);
          const hash = createHash('sha256');
          for await (const chunk of createReadStream(plain)) hash.update(chunk);
          const sha256 = hash.digest('hex');
          if (backup.sha256 && backup.sha256 !== sha256) throw new Error('Archive differs from the source snapshot');
          if (retrieved) await rename(encrypted, join(backupDir, backup.id + '.rfg'));
          event('Requiring an empty target distinct from source machine');
          const evidence = await transferUpload(server, { action: 'recover', backupId: backup.id, sourceMachineId: backup.sourceMachineId, sha256 }, plain);
          store.put('recoveries', { ...evidence, serverId: server.id });
          store.put('backups', { ...backup, recoveryStatus: evidence.passed ? 'verified' : 'failed', lastRecoveryAt: evidence.checkedAt });
          try {
            const inventory = await runRemote(server, { action: 'discover' });
            store.put('servers', { ...server, inventory });
          } catch { event('Recovery evidence saved. Refresh target inventory when the connection is available.'); }
          if (!evidence.passed) throw new Error('Restored workloads failed health checks; evidence is saved for diagnosis');
          event('Selected Compose workloads recovered and application checks passed');
          return evidence;
        } finally { await rm(staging, { recursive: true, force: true }); }
      };
    },
    backup(server, body) {
      if (body.confirmDowntime !== true) throw new InputError('Confirm service downtime for a consistent snapshot');
      const paths = validateProjectPaths(body.paths);
      const healthChecks = validateHealthChecks(body.healthChecks || []);
      if (!server.inventory) throw new InputError('Discover the server first');
      return async event => {
        const backupId = randomUUID();
        await mkdir(backupDir, { recursive: true, mode: 0o700 });
        const destination = join(backupDir, backupId + '.rfg');
        const partial = destination + '.partial';
        try {
          event('Validating Compose coverage and creating database dumps');
          event('Source containers will stop briefly while project files and volumes are captured');
          const summary = await runRemote(server, { action: 'prepare', backupId, paths, healthChecks }, { timeout: 1800000 });
          event('Source services restarted. Downloading and encrypting snapshot');
          await transferDownload(server, { action: 'download', backupId }, input => encryptStream(input, partial, config.key, summary));
          await rename(partial, destination);
          let backup = store.put('backups', { id: backupId, serverId: server.id, ...summary, file: backupId + '.rfg', status: 'created', recoveryStatus: 'untested' });
          try {
            event('Copying encrypted snapshot to configured storage');
            backup = store.put('backups', { ...backup, storage: await storage.put(backupId, destination), replicationStatus: 'succeeded' });
          } catch {
            store.put('backups', { ...backup, replicationStatus: 'failed' });
            event('External storage copy failed; encrypted local snapshot is retained');
            throw new Error('Backup saved locally but external replication failed');
          }
          event('Encrypted snapshot saved; recovery remains untested');
          return { backupId: backup.id, bytes: summary.bytes };
        } catch (error) {
          if (!store.get('backups', backupId)) await unlink(destination).catch(() => {});
          throw error;
        } finally {
          await unlink(partial).catch(() => {});
          try { await runRemote(server, { action: 'cleanup', backupId }); }
          catch { event('Remote plaintext snapshot cleanup could not be confirmed; inspect /var/lib/reforge/' + backupId + '.tar'); }
        }
      };
    }
  };
}
