import test from 'node:test';
import assert from 'node:assert/strict';
import { parseStatus } from '../src/monitoring.js';

test('status accepts bounded readings and normalizes missing fields to unknown', () => {
  const report = parseStatus(JSON.stringify({
    uptimeSeconds: 0xffffffff,
    memory: { total: Number.MAX_SAFE_INTEGER, available: 0 },
    disk: null,
    load: [0, 0.25, 1_000_000],
    services: { ssh: 'active', docker: 'inactive' }
  }));
  assert.deepEqual(report.memory, { total: Number.MAX_SAFE_INTEGER, available: 0 });
  assert.deepEqual(report.disk, { total: null, available: null });
  assert.equal(report.services.ssh, 'active');
  assert.equal(report.services.docker, 'inactive');
  assert.equal(report.services.nginx, null);
  assert.equal(parseStatus('{"memory":{"total":42}}').memory.available, null);
});

test('status rejects invalid schema, over-bound values, and untrusted enum strings', () => {
  for (const value of [
    null, [], {}, { action: 'status' }, { uptimeSeconds: -1 }, { uptimeSeconds: 0x100000000 },
    { uptimeSeconds: '23' }, { uptimeSeconds: 2.5 }, { memory: { total: 2 ** 53 } },
    { disk: { total: 1024, available: 1025 } }, { disk: { total: 1024, free: 512 } },
    { services: { ssh: '<img src=x>' } }, { services: { customized: 'active' } },
    { load: [0, 1] }, { load: [0, 1, 1_000_001] }, { load: [0, 1, '0'] }
  ]) assert.throws(() => parseStatus(JSON.stringify(value)), { status: 502 }, JSON.stringify(value));
  assert.throws(() => parseStatus('{"load":[1e309,0,0]}'), { status: 502 });
  assert.throws(() => parseStatus('{'), { status: 502 });
});
