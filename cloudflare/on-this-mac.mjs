// The worker with a database in memory, for trying it out without Cloudflare:
//   node cloudflare/on-this-mac.mjs [port, 8799]      READ_KEY is "read"
import { createServer } from 'node:http';
import { DatabaseSync } from 'node:sqlite';
import worker from './worker.js';

/** As much of D1 as the worker uses. */
export function database() {
  const db = new DatabaseSync(':memory:');
  const prepare = (sql, values = []) => {
    const all = () => ({ results: db.prepare(sql).all(...values) });
    return { bind: (...v) => prepare(sql, v), all: async () => all(), first: async () => all().results[0] ?? null, run: async () => all(), now: all };
  };
  const batch = async list => {
    db.exec('BEGIN');
    try { const done = list.map(one => one.now()); db.exec('COMMIT'); return done; } catch (e) { db.exec('ROLLBACK'); throw e; }
  };
  return { prepare, batch };
}
export const environment = () => ({ DB: database(), SECRET: 'test', READ_KEY: 'read' });

if (process.argv[1] === import.meta.filename) {
  const env = environment(), port = Number(process.argv[2]) || 8799;
  createServer(async (q, r) => {
    const parts = []; for await (const p of q) parts.push(p);
    const body = ['GET', 'HEAD'].includes(q.method) ? undefined : Buffer.concat(parts);
    const a = await worker.fetch(new Request(`http://127.0.0.1:${port}${q.url}`, { method: q.method, headers: { ...q.headers, 'CF-Connecting-IP': q.socket.remoteAddress }, body }), env);
    console.log(q.method, q.url, body?.length ?? '', a.status);
    r.writeHead(a.status, Object.fromEntries(a.headers)); r.end(Buffer.from(await a.arrayBuffer()));
  }).listen(port, '127.0.0.1', () => console.log('listening on', port));
}
