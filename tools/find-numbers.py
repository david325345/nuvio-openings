#!/usr/bin/env python3
"""The numbers every anime here has elsewhere: IMDb, TMDB, TheTVDB, AniList, AniDB, Kitsu and more.
  python3 tools/find-numbers.py            once a week on GitHub, after the rest

They come from the tables Nuvio goes by, and from Wikidata where those know nothing. A new anime that none of them
has at IMDb is looked for in Cinemeta by its name.
  Fribb/anime-lists (ODbL), anibridge/anibridge-mappings (MIT), Wikidata (CC0).
data/numbers.json    {"<MyAnimeList id>": {"ids": {...}, "also": {"imdb": [...]}}}; `ids` go into every record
                     about the anime, `also` are other numbers it has at the same site.
data/imdb.json       which anime an IMDb number is, by season: {"tt…": [{"mal": 1, "season": 2, "offset": 12}]}.
data/by-hand.json    {"<MyAnimeList id>": {"imdb": "tt…"}}: what somebody looked up. It wins over the tables."""
import collections, concurrent.futures, datetime, difflib, glob, json, os, re, unicodedata, urllib.parse, urllib.request
import anime_file
from anime_file import CINEMETA, DATA, IMDB, INDEX, MAL, NUMBERS, animethemes_numbers, cinemeta, load, save_index, show_numbers, write

AGENT = {'User-Agent': 'nuvio-openings/2'}
FRIBB = os.environ.get('FRIBB', 'https://raw.githubusercontent.com/Fribb/anime-lists/master/anime-list-full.json')
ANIBRIDGE = os.environ.get('ANIBRIDGE', 'https://github.com/anibridge/anibridge-mappings/releases/download/v3/mappings.min.json')
WIKIDATA = os.environ.get('WIKIDATA', 'https://query.wikidata.org/sparql')
QUESTION = 'SELECT DISTINCT ?mal ?imdb ?tv ?movie ?tvdb WHERE { ?x wdt:P4086 ?mal . OPTIONAL{?x wdt:P345 ?imdb} OPTIONAL{?x wdt:P4983 ?tv} OPTIONAL{?x wdt:P4947 ?movie} OPTIONAL{?x wdt:P4835 ?tvdb} }'
SAME = {'anilist': 'anilist_id', 'anidb': 'anidb_id', 'kitsu': 'kitsu_id', 'tvdb': 'tvdb_id', 'anisearch': 'anisearch_id', 'livechart': 'livechart_id', 'ann': 'animenewsnetwork_id', 'animeplanet': 'anime-planet_id', 'simkl': 'simkl_id'}
TITLE = re.compile(r'tt\d{5,10}')

def fetch(place, more={}):
    with urllib.request.urlopen(urllib.request.Request(place, headers={**AGENT, **more}), timeout=120) as r: return json.load(r)

def tables():
    """What Fribb's table and AniBridge say: {MyAnimeList id: {"ids", "also", "film"}}."""
    found, bridge, by_anilist = {}, fetch(ANIBRIDGE), {}
    for x in fetch(FRIBB):
        if not x.get('mal_id') or x['mal_id'] in found: continue
        ids = {k: x[of] for k, of in SAME.items() if x.get(of)}
        titles = [t for t in x.get('imdb_id') or [] if TITLE.fullmatch(t)]; tmdb = x.get('themoviedb_id') or {}
        if titles: ids['imdb'] = titles[0]
        for kind in ('tv', 'movie'):
            of = tmdb.get(kind); of = of[0] if isinstance(of, list) and of else of
            if of and 'tmdb' not in ids: ids.update(tmdb=of, tmdbKind=kind)
        for site in ('tvdb', 'tmdb'):
            if site in ids and isinstance(season := (x.get('season') or {}).get(site), int): ids[site + 'Season'] = season
        if 'tvdbSeason' in ids and isinstance(offset := (x.get('episode_offset') or {}).get('tvdb'), int) and offset: ids['tvdbOffset'] = offset
        found[x['mal_id']] = {'ids': ids, 'also': titles[1:], 'film': x.get('type') == 'MOVIE'}
        if x.get('anilist_id'): by_anilist[x['anilist_id']] = found[x['mal_id']]
    shows = collections.defaultdict(set)      # the MyAnimeList ids of a show at TheTVDB
    for name, targets in bridge.items():
        if not name.startswith('anilist:') or not name[8:].isdigit() or not isinstance(targets, dict): continue
        told = collections.defaultdict(list)
        for t in targets:
            site, _, rest = t.partition(':'); told[site].append(rest.split(':')[0])
        one = by_anilist.get(int(name[8:]))
        if not one and told['mal'] and told['mal'][0].isdigit(): one = found.setdefault(int(told['mal'][0]), {'ids': {'anilist': int(name[8:])}, 'also': [], 'film': False})
        if not one: continue
        ids = one['ids']; one['shows'] = {int(n) for n in told['tvdb_show'] if n.isdigit()}
        for key, site in (('anidb', 'anidb'), ('tvdb', 'tvdb_show'), ('imdb', 'imdb_movie')):
            if key not in ids and told[site] and (TITLE.fullmatch if key == 'imdb' else str.isdigit)(told[site][0]): ids[key] = told[site][0]
        for site, kind in (('tmdb_show', 'tv'), ('tmdb_movie', 'movie')):
            if 'tmdb' not in ids and told[site] and told[site][0].isdigit(): ids.update(tmdb=told[site][0], tmdbKind=kind)
    for mal, one in found.items():
        one['shows'] = one.get('shows', set()) | ({int(one['ids']['tvdb'])} if 'tvdb' in one['ids'] else set())
        for show in one['shows']: shows[show].add(mal)
    # A season the tables know only by TheTVDB's numbering belongs to the title its other seasons have, as Nuvio takes it.
    late = {}
    for mal, one in found.items():
        if 'imdb' in one['ids'] or one['film']: continue
        others = collections.Counter(found[o]['ids']['imdb'] for show in one['shows'] for o in shows[show] if 'imdb' in found[o]['ids'] and not found[o]['film'])
        if others: late[mal] = min(others, key=lambda t: (-others[t], t))
    for mal, title in late.items(): found[mal]['ids']['imdb'] = title
    return found

def wikidata():
    told = collections.defaultdict(lambda: collections.defaultdict(set))
    for x in fetch(WIKIDATA + '?' + urllib.parse.urlencode({'query': QUESTION}), {'Accept': 'application/sparql-results+json'})['results']['bindings']:
        if not x['mal']['value'].isdigit(): continue
        for k, v in x.items():
            if k != 'mal' and (TITLE.fullmatch if k == 'imdb' else str.isdigit)(v['value']): told[int(x['mal']['value'])][k].add(v['value'])
    return told

def plain(name): return re.sub(r'[^\w]+', ' ', unicodedata.normalize('NFKD', name or '').lower()).strip()

def alike(anime, name): return max((difflib.SequenceMatcher(None, plain(n), plain(name)).ratio() for n in (anime['title'], anime['english'], *anime['synonyms']) if n), default=0)

def fits(anime, title, has_one):
    """Whether an IMDb number of Wikidata's is this anime: some are another part's, or a wholly different film's."""
    there = cinemeta(title)
    if not there: return False
    like = alike(anime, there['title']); year = bool(anime['year'] and there.get('year')) and abs(anime['year'] - there['year']) <= 1
    return year and like >= .6 if has_one else year or like >= .8

def look_for(anime, film):
    """The IMDb number of the only title in Cinemeta with this name and year, unless it says it's no animation."""
    kind = 'movie' if film else 'series'; found = {}
    for name in dict.fromkeys(n for n in (anime['english'], anime['title']) if n):
        for x in fetch(f'{CINEMETA}/catalog/{kind}/top/search={urllib.parse.quote(name, safe="")}.json').get('metas') or []:
            if TITLE.fullmatch(str(x.get('id'))) and str(x.get('releaseInfo'))[:4] == str(anime['year']) and alike(anime, x.get('name')) >= .95: found[x['id']] = x
    if len(found) != 1: return None
    genres = (fetch(f'{CINEMETA}/meta/{kind}/{min(found)}.json').get('meta') or {}).get('genres')
    return min(found) if not genres or 'Animation' in genres else None

def main():
    lines = {a['mal']: a for a in load(INDEX, [])}; found, told, before = tables(), wikidata(), load(NUMBERS, {})
    # Half a table would look like thousands of numbers gone.
    if len(found.keys() & lines.keys()) < .9 * len(lines): raise SystemExit('the tables know too few of the anime here, something is wrong')
    todo = [(mal, title, 'imdb' in found[mal]['ids']) for mal in sorted(found.keys() & lines.keys()) for title in sorted(told[mal]['imdb'] if mal in told else ()) if title not in (found[mal]['ids'].get('imdb'), *found[mal]['also'])]
    def judge(one):
        mal, title, has_one = one; was = before.get(str(mal), {})
        if title in (was.get('ids', {}).get('imdb'), *was.get('also', {}).get('imdb', [])): return True      # looked at already
        try: return fits(lines[mal], title, has_one)
        except (OSError, ValueError, AttributeError) as e: print('no answer about', title, type(e).__name__); return False
    with concurrent.futures.ThreadPoolExecutor(4) as pool: good = list(pool.map(judge, todo))
    for (mal, title, _), yes in zip(todo, good):
        ids, also = found[mal]['ids'], found[mal]['also']
        if yes and 'imdb' in ids: also.append(title)
        elif yes: ids['imdb'] = title
    for mal in found.keys() & told.keys():
        ids, of = found[mal]['ids'], told[mal]
        if not of['imdb'] & {ids.get('imdb'), *found[mal]['also']}: continue      # not sure it's the same anime
        for kind in ('movie', 'tv') if found[mal]['film'] else ('tv', 'movie'):
            if 'tmdb' not in ids and len(of[kind]) == 1: ids.update(tmdb=min(of[kind]), tmdbKind=kind)
        if 'tvdb' not in ids and len(of['tvdb']) == 1 and not found[mal]['film']: ids['tvdb'] = min(of['tvdb'])
    for mal in sorted(found.keys() & lines.keys()):
        ids, was = found[mal]['ids'], before.get(str(mal), {}).get('ids', {}).get('imdb')
        if 'imdb' in ids: continue
        if was: ids['imdb'] = was; continue
        if (lines[mal]['year'] or 0) < datetime.date.today().year - 1: continue      # the older ones were looked for by hand
        try: title = look_for(lines[mal], found[mal]['film'])
        except (OSError, ValueError, AttributeError, TypeError) as e: print('no answer about', mal, type(e).__name__); continue
        if title: ids['imdb'] = title
    by_hand = load(os.path.join(DATA, 'by-hand.json'), {})
    for mal, ids in by_hand.items():
        one = found.setdefault(int(mal), {'ids': {}, 'also': [], 'film': False})
        one['also'] = [t for t in one['also'] if t != ids.get('imdb')]; one['ids'].update(ids)

    titles = collections.defaultdict(list)
    for mal, one in sorted(found.items()):
        for title in dict.fromkeys(t for t in (one['ids'].get('imdb'), *one['also']) if t):
            place = {k: one['ids'][of] for k, of in (('season', 'tvdbSeason'), ('offset', 'tvdbOffset')) if of in one['ids']} if title == one['ids'].get('imdb') else {}
            titles[title].append({'mal': mal, **place})
    sent = {os.path.basename(p)[:-5] for d in ('shared', 'anonymous') for p in glob.glob(os.path.join(DATA, d, '*.json'))}
    here = lines.keys() | {int(s[4:]) for s in sent if s.startswith('mal-')} | {x['mal'] for s in sent for x in titles.get(s, ())}
    numbers = {}
    records = {mal: load(os.path.join(MAL, f'{mal}.json')) for mal in lines}
    for mal in sorted(here):
        one = found.get(mal, {'ids': {}, 'also': []}); own = animethemes_numbers(records[mal]['anime']) if mal in lines else {}; ids = {k: str(v) for k, v in one['ids'].items()}
        # Where the two know different numbers the tables are right nearly always, unless they took another anime for this one.
        ids = {**ids, **own} if 'anilist' in own and ids.get('anilist', own['anilist']) != own['anilist'] else {**own, **ids}
        numbers[str(mal)] = {'ids': {**ids, 'mal': str(mal)}, **({'also': {'imdb': one['also']}} if one['also'] else {})}
    write(NUMBERS, numbers); write(IMDB, {t: of for t, of in sorted(titles.items()) if any(x['mal'] in here for x in of)}); anime_file.kept.cache_clear()
    changed = 0
    for mal, record in records.items():
        new = {**{k: v for k, v in record.items() if k not in ('ids', 'also')}, **numbers[str(mal)]}
        if new != record: write(os.path.join(MAL, f'{mal}.json'), new); changed += 1
        lines[mal].update(anime_file.for_page(numbers[str(mal)]['ids']))
    save_index(lines.values())
    for d in ('shared', 'anonymous'):
        for path in glob.glob(os.path.join(DATA, d, '*.json')):
            old = load(path); more = show_numbers(os.path.basename(path)[:-5], old); new = {**old, **more, 'ids': {**old.get('ids', {}), **more.get('ids', {})}}
            if new != old: write(path, new); changed += 1
    have = lambda site: sum(site in numbers[str(mal)]['ids'] for mal in lines)
    print(f'{len(lines)} anime, {changed} records renewed;', ', '.join(f'{site} {have(site)}' for site in ('imdb', 'tmdb', 'tvdb', 'anilist', 'anidb', 'kitsu', *list(SAME)[4:])))

if __name__ == '__main__': main()
