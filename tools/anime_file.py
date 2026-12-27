"""One anime's file data/mal/<MyAnimeList id>.json, its line in data/index.json and its other numbers in data/ids.json."""
import datetime, functools, json, os, re, urllib.error, urllib.request

ROOT = os.environ.get('OPENINGS_ROOT') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data'); MAL = os.path.join(DATA, 'mal'); INDEX = os.path.join(DATA, 'index.json'); IDS = os.path.join(DATA, 'ids.json'); NEWS = os.path.join(DATA, 'news.json'); ADDED = os.path.join(DATA, 'added.json')
NUMBERS = os.path.join(DATA, 'numbers.json'); IMDB = os.path.join(DATA, 'imdb.json')      # find-numbers.py
SITES = {'ANILIST': 'anilist', 'ANIDB': 'anidb', 'KITSU': 'kitsu', 'ANN': 'ann', 'LIVECHART': 'livechart'}
CINEMETA = os.environ.get('CINEMETA', 'https://v3-cinemeta.strem.io')
SITE = os.environ.get('ANIMETHEMES_API', 'https://rs.animethemes.moe/graphql')
FIELDS = '''
 id slug siteUrl title{romaji english native} synonyms{text language} format season year
 resourcesV2{site externalId link} series{nodes{title{romaji}}} studios{nodes{name}}
 themes{id type sequence slug group{name}
  song{title{romaji native} resourcesV2{site externalId link}} staff{alias role artist{name{main native}}}
  entries{id version episodes notes nsfw spoiler
   videos{nodes{id link source resolution overlap nc lyrics subbed uncen size tags audio{id link size}}}}}'''
QUESTION = 'query($id:[Int!]){filterAnimeByExternalSite(site:MAL,id:$id){' + FIELDS + '}}'

def write(path, thing):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.new', 'w') as f: json.dump(thing, f, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    os.replace(path + '.new', path)

def load(path, otherwise=None):
    if not os.path.exists(path): return otherwise
    with open(path) as f: return json.load(f)

def ask(mal):
    """What AnimeThemes says about an anime, or None when it isn't there."""
    question = urllib.request.Request(SITE, json.dumps({'query': QUESTION, 'variables': {'id': [mal]}}).encode(), {'Content-Type': 'application/json', 'User-Agent': 'nuvio-openings/2'})
    with urllib.request.urlopen(question, timeout=60) as r: found = json.load(r)['data']['filterAnimeByExternalSite']
    return {**found[0], 'themes': [t for a in found for t in a['themes']]} if found else None

def audios(anime):
    """Every sound of the anime once, with its theme and entry."""
    for theme in anime['themes']:
        for entry in theme['entries']:
            for video in entry['videos']['nodes']:
                if video.get('audio'): yield theme, entry, video['audio']

@functools.lru_cache(None)
def kept(path): return load(path, {})

def animethemes_numbers(anime):
    ids = {}
    for r in anime['resourcesV2']:
        if r['externalId'] and r['site'] in SITES: ids.setdefault(SITES[r['site']], str(r['externalId']))
    return ids

def show_numbers(show, record):
    """{"ids", "also"}: what find-numbers.py knows about a show viewers told of. For one by its IMDb number it's
    what all of its anime have in common that the record's seasons are; nothing when it's no anime."""
    if show.startswith('mal-'): return kept(NUMBERS).get(show[4:], {})
    anime, seasons = kept(IMDB).get(show, []), {x['season'] for kind in ('files', 'openings') for x in record.get(kind, [])}
    of = [kept(NUMBERS).get(str(x['mal']), {}).get('ids', {}) for x in anime if len(anime) == 1 or x.get('season') in seasons]
    ids = dict(set.intersection(*(set(x.items()) for x in of))) if of else {}
    return {'ids': {**ids, 'imdb': show}} if ids else {}

def for_page(ids): return {'imdb': ids.get('imdb'), **{k: int(ids[k]) if ids.get(k) else None for k in ('anilist', 'anidb', 'kitsu')}}

def compose(mal, anime, fingerprint):
    """The file and its line for the page. `fingerprint` gives a sound's fingerprint by its number, or None.
    Nothing when none of the sounds has one."""
    sounds, songs, places = {}, [], {}
    for theme in anime['themes']:
        for entry in theme['entries']:
            # Every sound of the entry is kept, the first one stands for it on the page.
            of = [v['audio'] for v in entry['videos']['nodes'] if v.get('audio')]
            for a in of:
                known = fingerprint(a['id'])
                if known: sounds[str(a['id'])] = known
            audio = next((a['id'] for a in of if str(a['id']) in sounds), None)
            if audio is None: continue
            if audio in places:
                song = songs[places[audio]]; both = [e for e in (song['episodes'], entry['episodes']) if e]
                song['episodes'] = ', '.join(both) if len(both) == 2 else None; continue
            places[audio] = len(songs); s = sounds[str(audio)]
            songs.append({'slug': theme['slug'], 'version': entry['version'] or 1, 'episodes': entry['episodes'], 'group': (theme['group'] or {}).get('name'), 'seconds': s['seconds'],
                          'song': ((theme['song'] or {}).get('title') or {}).get('romaji'), 'bytes': len(s['signature'])})
    if not sounds: return None
    numbers = kept(NUMBERS).get(str(mal), {}); numbers = {**numbers, 'ids': {**animethemes_numbers(anime), **numbers.get('ids', {}), 'mal': str(mal)}}
    t = anime['title']
    return {'format': 2, 'source': 'AnimeThemes.moe', 'anime': anime, 'sounds': sounds, **numbers}, {
        'mal': mal, **for_page(numbers['ids']), 'title': t['romaji'] or '?', 'english': t['english'], 'native': t['native'],
        'synonyms': [s['text'] for s in anime['synonyms']], 'year': anime['year'], 'season': anime['season'], 'songs': songs}

def first_day(of):
    """The day a show or a film of Cinemeta's came out: its own, or its first episode's."""
    days = [of.get('released')] + sorted(str(v.get('released') or v.get('firstAired') or '') for v in of.get('videos') or [] if isinstance(v, dict) and v.get('season'))
    return next((d[:10] for d in days if isinstance(d, str) and re.match(r'(?:19|20)\d\d-\d\d-\d\d', d)), None)

def cinemeta(imdb):
    """Name, year, kind and first day of an IMDb number, from the same open catalogue Nuvio uses. None when it isn't there."""
    for kind in ('series', 'movie'):
        question = urllib.request.Request(f'{CINEMETA}/meta/{kind}/{imdb}.json', headers={'User-Agent': 'nuvio-openings/2'})
        try:
            with urllib.request.urlopen(question, timeout=15) as r: of = json.load(r).get('meta')
        except urllib.error.HTTPError as e:
            if e.code != 404: raise
            continue
        name = of.get('name') if isinstance(of, dict) else None
        if not isinstance(name, str) or not name.strip(): continue
        year = re.match(r'(?:19|20)\d\d', str(of.get('releaseInfo') or of.get('year') or ''))
        return {'title': name.strip()[:200], 'kind': 'film' if kind == 'movie' else 'series', 'imdb': imdb, **({'year': int(year[0])} if year else {}), **({'released': day} if (day := first_day(of)) else {})}
    return None

def add_news(kind, new):
    """data/news.json: what came last from "viewers" and from "animethemes", for the page. `new` are entries
    without a day, the first one on top; an older entry about the same anime gives way."""
    if not new: return
    news = load(NEWS, {}); same = lambda e: (e['show'], e.get('season')); fresh = {same(e) for e in new}
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    news[kind] = ([{**e, 'on': today} for e in new] + [e for e in news.get(kind, []) if same(e) not in fresh])[:40]
    write(NEWS, news)

def save_index(lines):
    """The page's list, and which MyAnimeList number belongs to another site's. A number that two of
    them share is left out: only the episode would tell which one it is."""
    lines = sorted(lines, key=lambda a: (-(a['year'] or 0), -a['mal'])); ids = {}
    for site in ('anilist', 'kitsu', 'anidb'):
        numbers = {}
        for a in lines:
            if a.get(site): numbers.setdefault(str(a[site]), []).append(a['mal'])
        ids[site] = {n: mal[0] for n, mal in numbers.items() if len(mal) == 1}
    had = {a['mal']: {s['slug'] for s in a['songs']} for a in load(INDEX, [])}
    if had: add_news('animethemes', [{'show': f"mal-{a['mal']}", 'songs': new} for a in lines if (new := [n for n in dict.fromkeys(s['slug'] for s in a['songs']) if n not in had.get(a['mal'], ())])])
    write(INDEX, lines); write(IDS, ids)
