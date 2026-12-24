"""Once a week: what is new at AnimeThemes.
  python3 tools/update.py ask             asks for the whole list (about 51 questions, one a second), renews what
                                          the files say about each anime, and writes down what has no fingerprint
  python3 tools/update.py make [--most N] on a Mac: makes the fingerprints of the N newest of those, 30 unless told

data/missing.json is the list between the two: {"audio": its number, "anime": MyAnimeList numbers, "link", "size"}.
AnimeThemes' rules (read 2026-12-24): 90 questions a minute, only a handful of sounds from the site; hundreds have
to come from their Full Backup. So the sounds go one after another with a pause, and few at a time."""
import json, os, subprocess, sys, tempfile, time, urllib.error, urllib.request
from anime_file import DATA, FIELDS, INDEX, MAL, SITE, ask as ask_about, audios, compose, load, save_index, write

MISSING = os.path.join(DATA, 'missing.json'); AGENT = {'User-Agent': 'nuvio-openings/2'}
QUESTION = 'query($a:String){animeConnection(pagination:{first:100,after:$a}){pageInfo{hasNextPage endCursor} nodes{' + FIELDS + '}}}'
SEASONS = ['WINTER', 'SPRING', 'SUMMER', 'FALL']

def fetch(request, tries=4):
    for n in range(tries):
        try:
            with urllib.request.urlopen(request, timeout=60) as r: return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or n == tries - 1: raise
            time.sleep(int(e.headers.get('Retry-After') or 0) or 30 * (n + 1))
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if n == tries - 1: raise
            time.sleep(30 * (n + 1))

def everything():
    after, found = None, []
    while True:
        began = time.time()
        answer = json.loads(fetch(urllib.request.Request(SITE, json.dumps({'query': QUESTION, 'variables': {'a': after}}).encode(), {'Content-Type': 'application/json', **AGENT})))
        if answer.get('errors'): raise SystemExit('AnimeThemes says: ' + json.dumps(answer['errors'])[:300])
        part = answer['data']['animeConnection']; found += part['nodes']
        if not part['pageInfo']['hasNextPage']: return found
        after = part['pageInfo']['endCursor']; time.sleep(max(0, 1 - (time.time() - began)))

def by_number(all_anime):
    """A few numbers belong to two entries at AnimeThemes (parts of one season), and one entry has two."""
    by = {}
    for anime in all_anime:
        for mal in dict.fromkeys(r['externalId'] for r in anime['resourcesV2'] if r['site'] == 'MAL' and r['externalId']):
            by[mal] = {**by[mal], 'themes': by[mal]['themes'] + anime['themes']} if mal in by else anime
    return by

def latest():
    """What came into the database since this run began, so that the two don't meet in the same file."""
    if os.environ.get('GITHUB_ACTIONS'): subprocess.run(['git', 'pull', '-q', '--ff-only', 'origin', 'main'], check=True)

def newest_first(anime): return (-(anime['year'] or 0), -SEASONS.index(anime['season']) if anime['season'] in SEASONS else 0)

def ask():
    all_anime = everything(); by = by_number(all_anime); latest(); files = {int(f[:-5]) for f in os.listdir(MAL) if f.endswith('.json')}
    # Half a list would look like thousands of anime gone.
    if len(by) < .9 * len(files): raise SystemExit(f'only {len(by)} anime, something is wrong')
    only = files if '--known' in sys.argv else None      # for the sample: nothing but the anime already here
    lines, missing, changed = {a['mal']: a for a in load(INDEX, [])}, {}, 0
    for mal, anime in sorted(by.items(), key=lambda a: (newest_first(a[1]), -a[0])):
        if only is not None and mal not in only: continue
        path = os.path.join(MAL, f'{mal}.json'); old = load(path); sounds = old['sounds'] if old else {}
        for _, _, audio in audios(anime):
            known = sounds.get(str(audio['id']))
            # Another size is another sound under the old number.
            if known and known.get('bytesOfSound') in (None, audio['size']): continue
            anime_of = missing.setdefault(audio['id'], {'audio': audio['id'], 'anime': [], 'link': audio['link'], 'size': audio['size']})['anime']
            if mal not in anime_of: anime_of.append(mal)
        if old and old['anime'] != anime:
            made = compose(mal, anime, lambda audio: sounds.get(str(audio)))
            if made: write(path, made[0]); lines[mal] = made[1]; changed += 1
    if changed: save_index(lines.values())
    write(MISSING, list(missing.values()))
    print(f'{len(all_anime)} anime at AnimeThemes; {changed} files renewed, {len(missing)} sounds without a fingerprint ({sum(m["size"] for m in missing.values()) / 1e6:.0f} MB)')

def make():
    most = int(sys.argv[sys.argv.index('--most') + 1]) if '--most' in sys.argv else 30
    missing = load(MISSING, []); todo, made = missing[:most], {}
    if not todo: return print('nothing to make')
    with tempfile.TemporaryDirectory() as folder:
        tool, sound = os.path.join(folder, 'sign-folder'), os.path.join(folder, 'sound'); os.mkdir(sound)
        subprocess.run(['swiftc', '-O', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sign-folder.swift'), '-o', tool], check=True)
        for one in todo:
            try: data = fetch(urllib.request.Request(one['link'], headers=AGENT))
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e: print('no sound', one['link'].split('/')[-1], e); continue
            if len(data) != one['size']: print('not the whole sound', one['link'].split('/')[-1]); continue
            with open(os.path.join(sound, f'{one["audio"]}.ogg'), 'wb') as f: f.write(data)
            time.sleep(2)
        for line in subprocess.run([tool, sound], check=True, capture_output=True, text=True).stdout.splitlines():
            x = json.loads(line); number = int(x['name'].split('.')[0])
            if 'error' in x: print('no fingerprint', number, x['error']); continue
            made[number] = {'signature': x['signature'], 'sha256': x['sha256'], 'seconds': x['seconds'], 'soundFrom': 'AnimeThemes.moe'}
    for one in todo:
        if one['audio'] in made: made[one['audio']]['bytesOfSound'] = one['size']
    # The files are written from what AnimeThemes says about each anime now.
    wanted = sorted({mal for one in todo if one['audio'] in made for mal in one['anime']}); by = {}
    for mal in wanted:
        if anime := ask_about(mal): by[mal] = anime
        time.sleep(1)
    latest(); lines = {a['mal']: a for a in load(INDEX, [])}; done = set()
    for mal, anime in by.items():
        path = os.path.join(MAL, f'{mal}.json'); sounds = (load(path) or {'sounds': {}})['sounds']
        file = compose(mal, anime, lambda audio: made.get(audio) or sounds.get(str(audio)))
        if file: write(path, file[0]); lines[mal] = file[1]; done |= {int(i) for i in file[0]['sounds']} & made.keys()
    save_index(lines.values()); write(MISSING, [m for m in missing if m['audio'] not in done])
    print(f'{len(done)} of {len(todo)} fingerprints made, {len(missing) - len(done)} left')

if __name__ == '__main__':
    {'ask': ask, 'make': make}[sys.argv[1]]()
