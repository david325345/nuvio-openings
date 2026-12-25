# The inbox at Cloudflare

Nuvio sends here what it found when somebody shares without a GitHub account. `worker.js` keeps it in a D1 database until the workflow `take.yml` fetches it. That is planned four times an hour, but GitHub leaves many of the runs out, so it can take a few hours. It has no key to GitHub. The free plan is enough: at its daily limit it stops taking until midnight UTC, and Nuvio tries again another time.

## Setting it up

1. **Database**: in the Cloudflare dashboard open [D1 SQL database](https://dash.cloudflare.com/?to=/:account/workers/d1) › *Create Database*. Name: `nuvio-openings`, then *Create*. The worker makes the tables itself.
2. **Worker**: open [Workers & Pages](https://dash.cloudflare.com/?to=/:account/workers-and-pages) › *Create application* › *Start with Hello World!* › *Get started*. Name: `inbox`, then *Deploy*. Open *Edit code*, put all of `worker.js` in place of what is there and *Deploy* again.
   The worker's address has your account's subdomain in it (`inbox.<subdomain>.workers.dev`), and everybody can read it in Nuvio's source code. If it says something you don't want to show, change it now, for example to `nuvio-openings`: *Workers & Pages* › *Your subdomain* › *Change*. That changes the addresses of all your workers.
3. **Connect them**: the worker's *Bindings* tab › *Add binding* › *D1 database* › *Add binding*. Variable name: `DB`, database: `nuvio-openings`, then *Add binding*.
4. **Two passwords**: the worker's *Settings* › *Variables and Secrets* › *Add*, both of the type *Secret*. Long random ones, for example from a password manager:
   - `SECRET`: addresses and senders are hashed with it. Never change it, or nobody's entries can be connected any more.
   - `READ_KEY`: with this one the workflow may read.
5. **GitHub**: this repository's *Settings* › *Secrets and variables* › *Actions*:
   - *Secrets* › *New repository secret*: `OPENINGS_READ_KEY`, the same as `READ_KEY`.
   - *Variables* › *New repository variable*: `OPENINGS_INBOX`, the worker's address without a slash at the end (`https://inbox.….workers.dev`).
6. **Nuvio**: the same address goes to `OpeningInbox.published`.

To see that it works, open *Actions* › *Take contributions* › *Run workflow*. The log says how many it took from the inbox.

## When somebody sends nonsense

Find the wrong time in `votes/anonymous/<show>.json`; the 24 letters and digits next to it are the voice. In the database's *Console*:

```sql
-- what else came from the same Nuvio, and from the same address
SELECT day, show, season, episode, voice FROM contributions WHERE sender = (SELECT sender FROM contributions WHERE voice = 'THE VOICE');
SELECT day, show, season, episode, voice, sender FROM contributions WHERE address = (SELECT address FROM contributions WHERE voice = 'THE VOICE');

-- take back everything from that Nuvio, and take nothing more from it
INSERT OR IGNORE INTO blocked SELECT sender FROM contributions WHERE voice = 'THE VOICE';

-- the same for the address; a whole home, or many homes, can share one, so look first
INSERT OR IGNORE INTO blocked SELECT address FROM contributions WHERE voice = 'THE VOICE' AND address IS NOT NULL;

-- a mistake
DELETE FROM blocked WHERE who = '…';
```

The next run of the workflow takes their entries out of the database here. To take out everything that ever came without an account, delete the folders `votes/anonymous` and `data/anonymous`.

## What it knows about senders

A hash of the random number the sender's Nuvio made, and a hash of the network address for about 90 days. Both are made with `SECRET` and never leave the inbox. GitHub gets only the voice, which is another one for each episode.

Trying it out: `node --test cloudflare/test.mjs`, `python3 tools/test_contributions.py`, and `tools/test-server.py` tells how to do it with Nuvio.
