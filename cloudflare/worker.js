// Takes what viewers share without an account and keeps it until the workflow here fetches it (take.yml).
// It needs a D1 database bound as DB and two secrets: SECRET, which addresses and senders are hashed with,
// and READ_KEY, which the workflow proves itself with. It has no key to GitHub, so there is none to lose.
//
//   POST /v1/contributions            one finding, as Nuvio's OpeningContribution; X-Nuvio-Sender is a random UUID
//   GET  /v1/contributions?after=N&taken=M    those after number N, for the workflow only; up to M they are on
//                                             GitHub by now and are thrown away here
//
// Who sent what stays in this database and is never published. `voice` is what GitHub gets: the same for one
// sender and one episode, and nothing in it tells two episodes were sent by the same Nuvio.
const MOST_CHARACTERS = 65_536, SENDER_A_DAY = 100, ADDRESS_A_DAY = 300, AT_ONCE = 50, DAY = 86_400, ADDRESS_DAYS = 90;
const TABLES = [
  // Who sent something, to find the rest of it when one turns out to be nonsense.
  `CREATE TABLE IF NOT EXISTS contributions (day INTEGER NOT NULL, sender TEXT NOT NULL, address TEXT, voice TEXT NOT NULL,
    show TEXT NOT NULL, season INTEGER NOT NULL, episode INTEGER NOT NULL)`,
  // What they sent, only until the workflow has it.
  'CREATE TABLE IF NOT EXISTS waiting (n INTEGER PRIMARY KEY AUTOINCREMENT, sender TEXT NOT NULL, address TEXT NOT NULL, voice TEXT NOT NULL, body TEXT NOT NULL)',
  'CREATE INDEX IF NOT EXISTS by_sender ON contributions (sender, day)',
  'CREATE INDEX IF NOT EXISTS by_address ON contributions (address, day)',
  'CREATE INDEX IF NOT EXISTS by_voice ON contributions (voice)',
  'CREATE TABLE IF NOT EXISTS blocked (who TEXT PRIMARY KEY)'
];
let hasTables = false;

const answer = (thing, status = 200) => new Response(typeof thing === 'string' ? thing : JSON.stringify(thing), { status, headers: { 'Content-Type': 'application/json' } });
const whole = (x, low, high) => Number.isInteger(x) && low <= x && x <= high;

async function hash(secret, text) {
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const of = new Uint8Array(await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(text)));
  return [...of.slice(0, 12)].map(b => b.toString(16).padStart(2, '0')).join('');
}

/** A home has a whole /64 of IPv6 addresses, and its devices keep changing theirs. */
function network(ip) {
  if (!ip.includes(':') || ip.includes('.')) return ip.split(':').pop();
  const [head, tail] = ip.split('::').map(part => part ? part.split(':') : []);
  return (tail ? [...head, ...Array(Math.max(0, 8 - head.length - tail.length)).fill('0'), ...tail] : head).slice(0, 4).map(part => parseInt(part, 16).toString(16)).join(':');
}

async function take(request, env) {
  const id = request.headers.get('X-Nuvio-Sender') || '';
  if (!/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id)) return answer({ error: 'no sender' }, 400);
  if (Number(request.headers.get('Content-Length')) > 2 * MOST_CHARACTERS) return answer({ error: 'too long' }, 413);
  const body = await request.text();
  if (body.length > MOST_CHARACTERS) return answer({ error: 'too long' }, 413);
  let x;
  try { x = JSON.parse(body); } catch { return answer({ error: 'not JSON' }, 400); }
  // The numbers in it are checked where they are taken (tools/take-contributions.py).
  if (x?.format !== 1 || typeof x.show !== 'string' || !/^(mal-[1-9]\d{0,6}|tt\d{5,10})$/.test(x.show) || !whole(x.season, 1, 200) || !whole(x.episode, 1, 5000)) return answer({ error: 'not a finding' }, 400);

  const day = Math.floor(Date.now() / 1000 / DAY), from = network(request.headers.get('CF-Connecting-IP') || '');
  const [sender, address, voice] = await Promise.all([
    hash(env.SECRET, `sender|${id.toLowerCase()}`), hash(env.SECRET, `address|${from}`), hash(env.SECRET, `voice|${id.toLowerCase()}|${x.show}|${x.season}|${x.episode}`)
  ]);
  const now = await env.DB.prepare(`SELECT (SELECT COUNT(*) FROM contributions WHERE sender = ?1 AND day = ?3) AS bySender,
    (SELECT COUNT(*) FROM contributions WHERE address = ?2 AND day = ?3) AS byAddress,
    (SELECT COUNT(*) FROM blocked WHERE who IN (?1, ?2)) AS blocked`).bind(sender, address, day).first();
  // Whoever sends nonsense isn't told that it no longer gets anywhere.
  if (now.blocked) return answer({ taken: true }, 202);
  if (now.bySender >= SENDER_A_DAY || now.byAddress >= ADDRESS_A_DAY) return answer({ error: 'enough for today' }, 429);
  await env.DB.batch([
    env.DB.prepare('INSERT INTO contributions (day, sender, address, voice, show, season, episode) VALUES (?, ?, ?, ?, ?, ?, ?)').bind(day, sender, address, voice, x.show, x.season, x.episode),
    env.DB.prepare('INSERT INTO waiting (sender, address, voice, body) VALUES (?, ?, ?, ?)').bind(sender, address, voice, body)
  ]);
  return answer({ taken: true }, 202);
}

async function give(request, env, url) {
  const [told, right] = await Promise.all([request.headers.get('Authorization') || '', `Bearer ${env.READ_KEY}`].map(text => hash(env.SECRET, text)));
  if (told !== right) return answer({ error: 'not for you' }, 401);
  const [after, taken] = ['after', 'taken'].map(name => Number(url.searchParams.get(name)));
  if (![after, taken].every(n => whole(n, 0, Number.MAX_SAFE_INTEGER))) return answer({ error: 'after what?' }, 400);
  const [, found, removed] = await env.DB.batch([
    env.DB.prepare('DELETE FROM waiting WHERE n <= ?').bind(taken),
    env.DB.prepare(`SELECT n, voice, body FROM waiting WHERE n > ? AND sender NOT IN (SELECT who FROM blocked) AND address NOT IN (SELECT who FROM blocked)
      ORDER BY n LIMIT ${AT_ONCE}`).bind(after),
    env.DB.prepare('SELECT DISTINCT voice FROM contributions WHERE sender IN (SELECT who FROM blocked) OR address IN (SELECT who FROM blocked)')
  ]);
  // Looks through all of them, so only in one hour of the day.
  if (new Date().getUTCHours() === 3) await env.DB.prepare('UPDATE contributions SET address = NULL WHERE address IS NOT NULL AND day < ?').bind(Math.floor(Date.now() / 1000 / DAY) - ADDRESS_DAYS).run();
  // The bodies are JSON already; taking them apart again would only cost time.
  const rows = found.results.map(r => `{"n":${r.n},"voice":"${r.voice}","body":${r.body}}`);
  return answer(`{"new":[${rows.join(',')}],"more":${rows.length === AT_ONCE},"removed":${JSON.stringify(removed.results.map(r => r.voice))}}`);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== '/v1/contributions' || !['GET', 'POST'].includes(request.method)) return answer({ error: 'nothing here' }, 404);
    try {
      if (!env.SECRET || !env.READ_KEY || !env.DB) throw new Error('not set up: DB, SECRET and READ_KEY are needed');
      // Not one promise for all: at Cloudflare a request can't wait for what another one started.
      if (!hasTables) { await env.DB.batch(TABLES.map(t => env.DB.prepare(t))); hasTables = true; }
      return request.method === 'POST' ? await take(request, env) : await give(request, env, url);
    } catch (e) {
      // Nuvio keeps what it couldn't send and tries again another time.
      hasTables = false; console.error(e.message);
      return answer({ error: 'not now' }, 503);
    }
  }
};
