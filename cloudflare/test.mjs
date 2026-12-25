// node --test cloudflare/test.mjs
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { environment } from './on-this-mac.mjs';
import { readFileSync } from 'node:fs';
import worker from './worker.js';

// Cloudflare takes every named export for an entry point of its own, so the worker has none.
const network = new Function(`${readFileSync(new URL('./worker.js', import.meta.url), 'utf8').match(/^function network[^]*?^}/m)[0]}; return network;`)();

const id = n => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
const finding = (episode = 1, more = {}) => ({ format: 1, show: 'mal-52991', season: 1, episode, duration: 1440, size: 5e8, opening: { start: 90, end: 180 }, ...more });
const at = 'https://inbox.example/v1/contributions';
const send = (env, body, { from = 1, ip = '192.0.2.1', headers = {} } = {}) => worker.fetch(new Request(at, {
  method: 'POST', body: typeof body === 'string' ? body : JSON.stringify(body), headers: { 'X-Nuvio-Sender': id(from), 'CF-Connecting-IP': ip, ...headers }
}), env).then(r => r.status);
const read = async (env, after = 0, key = 'read', taken = 0) => {
  const r = await worker.fetch(new Request(`${at}?after=${after}&taken=${taken}`, { headers: { Authorization: `Bearer ${key}` } }), env);
  return r.status === 200 ? r.json() : r.status;
};
// The worker makes its tables once; each test has a database of its own.
const fresh = async () => { const env = environment(); await worker.fetch(new Request(at), { ...env, DB: null }); return env; };

test('what is sent waits for the workflow, once', async () => {
  const env = await fresh();
  assert.equal(await send(env, finding(1)), 202);
  assert.equal(await send(env, finding(2)), 202);
  const got = await read(env);
  assert.deepEqual(got.new.map(x => [x.n, x.body.episode]), [[1, 1], [2, 2]]);
  assert.deepEqual([got.more, got.removed], [false, []]);
  assert.deepEqual((await read(env, 1)).new.map(x => x.n), [2]);
  assert.deepEqual((await read(env, 2)).new, []);
  assert.equal((await read(env, 0)).new.length, 2, 'the workflow may fail after it asked');
  assert.deepEqual((await read(env, 0, 'read', 2)).new, [], 'taken ones are gone');
  assert.equal(await send(env, finding(3)), 202);
  assert.equal((await read(env, 2)).new[0].n, 3, 'numbers are never used again');
});

test('only the workflow may read', async () => {
  const env = await fresh(); await send(env, finding());
  assert.equal(await read(env, 0, 'other'), 401);
  assert.equal(await read(env, 0, ''), 401);
  assert.equal(await read(env, -1), 400);
  assert.equal(await read(env, 'x'), 400);
});

test('a voice is the same for one sender and episode, and tells nothing else', async () => {
  const env = await fresh();
  await send(env, finding(1)); await send(env, finding(1, { size: 7e8 })); await send(env, finding(2)); await send(env, finding(1), { from: 2 });
  const { new: all } = await read(env), v = all.map(x => x.voice);
  assert.equal(v[0], v[1]); assert.equal(new Set(v).size, 3); assert.match(v[0], /^[0-9a-f]{24}$/);
  assert.deepEqual(Object.keys(all[0]).sort(), ['body', 'n', 'voice']);
  const kept = JSON.stringify((await env.DB.prepare('SELECT * FROM contributions').all()).results) + JSON.stringify((await env.DB.prepare('SELECT sender, address FROM waiting').all()).results);
  assert.ok(!kept.includes('192.0.2') && !kept.includes('00000000-0000'), 'neither the address nor the number itself is kept');
});

test('nonsense is refused', async () => {
  const env = await fresh();
  for (const body of ['', 'x', '[]', 'null', '1', finding(0), finding(1.5), finding(1, { show: 'mal-0' }), finding(1, { show: '../x' }), finding(1, { show: 5 }), finding(1, { format: 2 }), finding(1, { season: '1' })])
    assert.equal(await send(env, body), 400, JSON.stringify(body));
  assert.equal(await send(env, finding(1, { title: 'x'.repeat(70_000) })), 413);
  assert.equal(await send(env, finding(), { headers: { 'X-Nuvio-Sender': 'me' } }), 400);
  assert.deepEqual((await read(env)).new, []);
  assert.equal((await worker.fetch(new Request('https://inbox.example/'), env)).status, 404);
  assert.equal((await worker.fetch(new Request(at, { method: 'DELETE' }), env)).status, 404);
});

test('one Nuvio and one address can send only so much a day', async () => {
  const env = await fresh();
  for (let i = 0; i < 100; i++) assert.equal(await send(env, finding(1 + i)), 202);
  assert.equal(await send(env, finding(1)), 429);
  for (let i = 0; i < 200; i++) assert.equal(await send(env, finding(1), { from: 100 + i }), 202);
  assert.equal(await send(env, finding(1), { from: 999 }), 429, 'a new number for each one does not help');
  assert.equal(await send(env, finding(1), { from: 999, ip: '192.0.2.2' }), 202);
});

test('more than fits at once is told in parts', async () => {
  const env = await fresh();
  for (let i = 0; i < 60; i++) await send(env, finding(1 + i));
  const first = await read(env); assert.equal(first.new.length, 50); assert.ok(first.more);
  const rest = await read(env, first.new.at(-1).n); assert.equal(rest.new.length, 10); assert.ok(!rest.more);
});

test('everything of one sender can be taken back and blocked', async () => {
  const env = await fresh();
  await send(env, finding(1)); await send(env, finding(2)); await send(env, finding(1), { from: 2 });
  const { new: all } = await read(env);
  await env.DB.prepare('INSERT OR IGNORE INTO blocked SELECT sender FROM contributions WHERE voice = ?').bind(all[0].voice).run();
  assert.equal(await send(env, finding(3)), 202, 'and is not told');
  const after = await read(env, 2);
  assert.deepEqual(after.new.map(x => x.voice), [all[2].voice]);
  assert.deepEqual(after.removed.sort(), [all[0].voice, all[1].voice].sort());
});

test('an address is kept as a hash for 90 days', async () => {
  const env = await fresh(); await send(env, finding(1));
  const day = Math.floor(Date.now() / 86_400_000), old = async () => (await env.DB.prepare('SELECT address FROM contributions').first()).address;
  const hour = Date.prototype.getUTCHours;
  try {
    Date.prototype.getUTCHours = () => 3; await read(env); assert.ok(await old());
    await env.DB.prepare('UPDATE contributions SET day = ?').bind(day - 91).run();
    Date.prototype.getUTCHours = () => 4; await read(env); assert.ok(await old());
    Date.prototype.getUTCHours = () => 3; await read(env); assert.equal(await old(), null);
  } finally { Date.prototype.getUTCHours = hour; }
});

test('homes, not devices', () => {
  assert.equal(network('192.0.2.7'), '192.0.2.7'); assert.equal(network('::ffff:192.0.2.7'), '192.0.2.7');
  assert.equal(network('2001:db8:1:2:aaaa::1'), network('2001:0db8:0001:0002:bbbb:1:2:3'));
  assert.notEqual(network('2001:db8:1:2::1'), network('2001:db8:1:3::1'));
  assert.equal(network('2001:db8::1'), '2001:db8:0:0');
});

test('without its settings it asks to come later', async () => {
  const env = environment();
  assert.equal(await send({ ...env, SECRET: undefined }, finding()), 503);
  assert.equal(await send({ ...env, DB: undefined }, finding()), 503);
});
