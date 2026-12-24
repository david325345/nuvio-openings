#!/usr/bin/env python3
"""Puts the fingerprints of work/made.jsonl together with what AnimeThemes says about each anime:
data/mal/<MyAnimeList id>.json for each anime and data/index.json for the page. Sounds that are only
in the old files (made from the site) stay.

  python3 tools/build-data.py [--only 52991,63712] [--since 2025]
"""
import json, os, sys
from anime_file import DATA, INDEX, MAL, ROOT, audios, compose, load, save_index, write

only = {int(n) for n in sys.argv[sys.argv.index('--only') + 1].split(',')} if '--only' in sys.argv else None
since = int(sys.argv[sys.argv.index('--since') + 1]) if '--since' in sys.argv else None      # leaves the older files as they are
made = {}
for line in open(os.path.join(ROOT, 'work/made.jsonl')):
    try: x = json.loads(line)
    except ValueError: continue
    made[x['audio']] = {'signature': x['signature'], 'sha256': x['sha256'], 'seconds': x['seconds'], 'bytesOfSound': x['bytesOfSound'], 'soundFrom': x.get('soundFrom', 'AnimeThemes Full Backup 2026-10-01')}
used = set(); without = 0; by = {}
for line in open(os.path.join(ROOT, 'work/anime.jsonl')):
    anime = json.loads(line)
    for _, _, a in audios(anime): a.pop('basename', None)      # the same as in link
    numbers = [r['externalId'] for r in anime['resourcesV2'] if r['site'] == 'MAL' and r['externalId']]
    if not numbers: without += len({a['id'] for _, _, a in audios(anime)} & made.keys())
    # A few numbers belong to two entries at AnimeThemes (parts of one season), and one entry has two.
    for mal in dict.fromkeys(numbers):
        if only and mal not in only or since and (anime['year'] or 0) < since: continue
        by[mal] = {**by[mal], 'themes': by[mal]['themes'] + anime['themes']} if mal in by else anime
lines = {a['mal']: a for a in load(INDEX, [])} if only or since else {}
for mal, anime in by.items():
    path = os.path.join(MAL, f'{mal}.json'); old = (load(path) or {}).get('sounds', {})
    found = compose(mal, anime, lambda audio: made.get(audio) or old.get(str(audio)))
    if found: write(path, found[0]); lines[mal] = found[1]; used |= found[0]['sounds'].keys()
save_index(lines.values())
if not (only or since):      # what has no fingerprint anywhere, for update.py
    missing = {}
    for mal, anime in sorted(by.items(), key=lambda x: -x[0]):
        for _, _, a in audios(anime):
            if str(a['id']) in used: continue
            entry = missing.setdefault(a['id'], {'audio': a['id'], 'anime': [], 'link': a['link'], 'size': a['size']})
            if mal not in entry['anime']: entry['anime'].append(mal)
    write(os.path.join(DATA, 'missing.json'), list(missing.values()))
    print(len(missing), 'sounds without a fingerprint')
files = [os.path.getsize(os.path.join(MAL, f)) for f in os.listdir(MAL)]
print(len(lines), 'anime,', len(used), 'sounds,', without, 'without a MyAnimeList number; all files %.0f MB, usual %.0f KB, largest %.0f KB, index %.1f MB'
      % (sum(files) / 1e6, sorted(files)[len(files) // 2] / 1e3, max(files) / 1e3, os.path.getsize(INDEX) / 1e6))
