"""Puts what viewers sent into the database.
  python3 tools/take-contributions.py            what is new among the repository's issues (on GitHub)
  python3 tools/take-contributions.py --folder F files F/*.json: {"user": 1, "body": "…"}, for trying it out

A viewer's Nuvio opens an issue with a JSON block, `Opening: <show> S01E02`, and closes it. Whatever they
write is only data here: every number is checked and nothing of it is run or copied as it is.

votes/<show>.json     who said what, one voice for each GitHub account. The times most of them agree on go to
data/shared/<show>.json, together with openings learned from episodes. When two disagree, there are none
                      until a third one decides. "None" is a voice too: the time doesn't fit.
data/mal/<id>.json    gets fingerprints of AnimeThemes' sounds that were missing.
votes/last.json       the last issue taken."""
import base64, collections, glob, json, os, re, sys, urllib.request
from anime_file import add_news, DATA, INDEX, MAL, ROOT, ask, audios, compose, load, save_index, write

VOTES = os.path.join(ROOT, 'votes'); LAST = os.path.join(VOTES, 'last.json')
TITLE = re.compile(r'Opening: (?:mal-|tt)\d+ S\d+E\d+'); BLOCK = re.compile(r'^```json\s*\n(.*)\n```\s*$', re.S | re.M)
SHOW = re.compile(r'mal-[1-9]\d{0,6}|tt\d{5,10}')
LINK = re.compile(r'https://a\.animethemes\.moe/[\w.-]+\.ogg')
MOST_SOUNDS, MOST_FILES, MOST_NAMES, MOST_ISSUES = 4, 5000, 5, 1000      # learned openings of a season in one language, files of a show, names of a file, issues at a time
LONGEST = {'opening': 180, 'ending': 240}
# From this length on it is a film, which ends with a whole song.
FILM, LONGEST_OF_FILM = 40 * 60, {**LONGEST, 'ending': 480}
IDS = {'imdb': re.compile(r'tt\d{5,10}'), **{k: re.compile(r'[1-9]\d{0,9}') for k in ('mal', 'anilist', 'anidb', 'kitsu', 'tmdb', 'tvdb')}}

def number(x, low, high): return isinstance(x, (int, float)) and not isinstance(x, bool) and low <= x <= high
def whole(x, low, high): return isinstance(x, int) and number(x, low, high)

def times(x, duration, longest):
    """Start and end in seconds, or None when they can't be an opening's or an ending's."""
    if not isinstance(x, dict) or not number(x.get('start'), 0, duration) or not number(x.get('end'), 0, duration + 1): return None
    return {'start': round(x['start'], 2), 'end': round(x['end'], 2)} if 5 <= x['end'] - x['start'] <= longest else None

def tracks(x):
    """Languages of the file's own sounds and subtitles, one for each track."""
    if not isinstance(x, dict): return None
    of = {kind: x.get(kind) for kind in ('audio', 'subtitles')}
    good = all(isinstance(l, list) and len(l) <= 100 and all(isinstance(c, str) and re.fullmatch(r'[a-z]{2,3}(-[a-z0-9]{2,8})*', c) for c in l) for l in of.values())
    return of if good and of['audio'] else None

def ids(x, show):
    """The show's numbers elsewhere."""
    if not isinstance(x, dict): x = {}
    of = {k: x[k] for k, shape in IDS.items() if isinstance(x.get(k), str) and shape.fullmatch(x[k])}
    return {**of, **({'mal': show[4:]} if show.startswith('mal-') else {'imdb': show})}

def signature(x):
    if not isinstance(x, str) or not 100 < len(x) < 400_000: return False
    try: base64.b64decode(x, validate=True); return True
    except ValueError: return False

def learned(x, duration):
    """The opening's own part of the episode, with its fingerprint."""
    if not isinstance(x, dict) or not isinstance(x.get('pieces'), list) or not 1 <= len(x['pieces']) <= 12: return None
    opening = times(x.get('opening'), duration, LONGEST['opening'])
    if not opening or not whole(x.get('episode'), 1, 5000): return None
    pieces = []
    for p in x['pieces']:
        if not isinstance(p, dict) or not number(p.get('start'), 0, duration) or not number(p.get('duration'), 1, 600) or not signature(p.get('signature')): return None
        pieces.append({'start': p['start'], 'duration': p['duration'], 'signature': p['signature']})
    # A part of it would take the place of a whole one.
    heard = sum(max(0, min(p['start'] + p['duration'], opening['end']) - max(p['start'], opening['start'])) for p in pieces)
    return {'episode': x['episode'], 'pieces': pieces, 'opening': opening} if heard >= .9 * (opening['end'] - opening['start']) else None

def read(body):
    block = BLOCK.search((body or '').replace('\r\n', '\n'))
    if not block: raise ValueError('no data')
    try: x = json.loads(block[1], parse_constant=lambda name: None)
    except RecursionError: raise ValueError('not data') from None
    if not isinstance(x, dict) or x.get('format') != 1 or not isinstance(x.get('show'), str) or not SHOW.fullmatch(x['show']): raise ValueError('not a show')
    if not whole(x.get('season'), 1, 200) or not whole(x.get('episode'), 1, 5000) or not number(x.get('duration'), 60, 6 * 3600): raise ValueError('not an episode')
    return x

def same(file, x, size, own):
    """The same file has the same size and length, or without the size its exact length and its tracks."""
    if (file['season'], file['episode']) != (x['season'], x['episode']): return False
    if size or file.get('size'): return file.get('size') == size and abs(file['duration'] - x['duration']) < 1
    return bool(own) and file.get('tracks') == own and abs(file['duration'] - x['duration']) < 0.05

def called(file, x, name, own):
    """The same name, length and sounds: some add-ons only say about how big a file is."""
    sounds = [t['audio'] for t in (file.get('tracks'), own) if t]
    return (file['season'], file['episode']) == (x['season'], x['episode']) and name in file.get('names', {}) and abs(file['duration'] - x['duration']) < 1 and (len(sounds) < 2 or sounds[0] == sounds[1])

def alike(a, b): return a is b if None in (a, b) else abs(a['start'] - b['start']) < 1 and abs(a['end'] - b['end']) < 1

def agreed(votes):
    """The times most viewers sent. Within a second it is the same; an even split decides nothing."""
    groups = []
    for v in votes:
        for g in groups:
            if alike(g[0], v): g.append(v); break
        else: groups.append([v])
    groups.sort(key=len, reverse=True)
    return groups[0][0] if groups and (len(groups) == 1 or len(groups[0]) > len(groups[1])) else None

def known(files):
    """The show's numbers most accounts sent; none where two are even."""
    said, best = collections.defaultdict(dict), {}
    for f in files:
        for user, of in f.get('ids', {}).items():
            for k, v in of.items(): said[k][user] = v
    for k, by in said.items():
        first = collections.Counter(by.values()).most_common(2)
        if len(first) == 1 or first[0][1] > first[1][1]: best[k] = first[0][0]
    return best

def take(contributions):
    """(GitHub account's number, contribution) of each, already checked by `read`."""
    votes, openings, themes = {}, {}, collections.defaultdict(dict)
    for user, x in contributions:
        show, duration = x['show'], x['duration']
        size, own = x['size'] if whole(x.get('size'), 1_000_000, 200 * 10**9) else None, tracks(x.get('tracks'))
        name = x['nameHash'] if isinstance(x.get('nameHash'), str) and re.fullmatch(r'[0-9a-f]{64}', x['nameHash']) else None
        files = votes.setdefault(show, load(os.path.join(VOTES, show + '.json'), []))
        wrong = x['wrong'] if isinstance(x.get('wrong'), list) else []
        said = {kind: t for kind, longest in (LONGEST if duration < FILM else LONGEST_OF_FILM).items() if (t := times(x.get(kind), duration, longest)) or kind in wrong}
        if said and (size or own or name):
            file = next((f for f in files if same(f, x, size, own)), None) or next((f for f in files if name and called(f, x, name, own)), None)
            if not file and any(said.values()) and len(files) < MOST_FILES:
                file = {'season': x['season'], 'episode': x['episode'], 'duration': duration, 'opening': {}, 'ending': {}, **({'size': size} if size else {}), **({'tracks': own} if own else {})}
                files.append(file)
            if file:
                for kind, t in said.items(): file[kind][str(user)] = t
                file.setdefault('ids', {})[str(user)] = ids(x.get('ids'), show)
                if name:
                    # The name each account has for it, so nobody can fill it with names.
                    for others in file.setdefault('names', {}).values():
                        if str(user) in others: others.remove(str(user))
                    file['names'].setdefault(name, []).append(str(user))
                    file['names'] = {n: of for n, of in file['names'].items() if of}
        sound = learned(x.get('learned'), duration)
        language = x.get('audioLanguage')      # a dub can have a song of its own
        known_as = {'language': language} if isinstance(language, str) and re.fullmatch(r'[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*', language) else {}
        if sound: openings.setdefault(show, []).append({'season': x['season'], 'sound': sound, **known_as})
        if show.startswith('mal-'):
            for t in (x.get('themes') if isinstance(x.get('themes'), list) else [])[:20]:
                if isinstance(t, dict) and isinstance(t.get('link'), str) and LINK.fullmatch(t['link']) and number(t.get('seconds'), 5, 600) and signature(t.get('signature')):
                    themes[int(show[4:])].setdefault(t['link'], {'signature': t['signature'], 'seconds': t['seconds'], 'soundFrom': 'viewer'})
    news = []
    for show, files in votes.items():
        place = os.path.join(DATA, 'shared', show + '.json'); old = load(place, {'format': 1, 'files': [], 'openings': []})
        new = {'format': 1, 'files': [], 'openings': list(old['openings'])}
        if numbers := known(files) or old.get('ids'): new['ids'] = numbers
        for f in sorted(files, key=lambda f: (f['season'], f['episode'], f.get('size') or 0, f['duration'])):
            best = {kind: b for kind in LONGEST if (b := agreed(list(f[kind].values())))}
            names = sorted(f.get('names', {}), key=lambda n: (-len(f['names'][n]), n))[:MOST_NAMES]
            if best: new['files'].append({**{k: v for k, v in f.items() if k not in LONGEST and k not in ('ids', 'names')}, **({'names': names} if names else {}), **best})
        for one in openings.get(show, []):
            of = [o for o in new['openings'] if (o['season'], o.get('language')) == (one['season'], one.get('language'))]
            if len(of) < MOST_SOUNDS and one['sound']['episode'] not in [o['sound']['episode'] for o in of]: new['openings'].append(one)
        if files: write(os.path.join(VOTES, show + '.json'), files)
        if new != old: write(place, new)
        had, has = ({(f['season'], f['episode']) for f in x['files']} for x in (old, new))
        for season in sorted({s for s, _ in has - had}): news.append({'show': show, 'season': season, 'episodes': sorted(e for s, e in has if s == season)})
    add_news('viewers', news)
    added = 0; lines = {a['mal']: a for a in load(INDEX, [])} if themes else {}
    for mal, of in themes.items():
        path = os.path.join(MAL, f'{mal}.json'); file = load(path) or {'sounds': {}}; anime = file.get('anime')
        # Sounds AnimeThemes got after the file was made aren't in it.
        if not anime or not of.keys() <= {a['link'] for _, _, a in audios(anime)}:
            try: anime = ask(mal) or anime
            except (OSError, ValueError, KeyError, TypeError) as e: print('AnimeThemes does not answer about', mal, type(e).__name__)
        if not anime: continue
        links = {a['id']: a['link'] for _, _, a in audios(anime)}
        new = [i for i, link in links.items() if link in of and str(i) not in file['sounds']]
        found = compose(mal, anime, lambda audio: file['sounds'].get(str(audio)) or of.get(links[audio])) if new else None
        if found: write(path, found[0]); lines[mal] = found[1]; added += len(new)
    if added: save_index(lines.values())
    return added

def list_shared():
    """data/viewers.json: how many episodes of each show viewers sent the times of. The page can't list a folder."""
    shows = sorted(glob.glob(os.path.join(DATA, 'shared', '*.json')))
    write(os.path.join(DATA, 'viewers.json'), {os.path.basename(p)[:-5]: len({(f['season'], f['episode']) for f in load(p)['files']}) for p in shows})

def issues(after):
    """New issues, the oldest first: (number, account, title, body). Closed or open is the same."""
    api, repository, token = os.environ.get('GITHUB_API_URL', 'https://api.github.com'), os.environ['GITHUB_REPOSITORY'], os.environ['GITHUB_TOKEN']
    found, page = [], 1
    while True:
        question = urllib.request.Request(f'{api}/repos/{repository}/issues?state=all&sort=created&direction=desc&per_page=100&page={page}',
                                          headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json', 'User-Agent': 'nuvio-openings/2'})
        with urllib.request.urlopen(question, timeout=30) as r: some = json.load(r)
        found += [(i['number'], i['user']['id'], i['title'], i['body']) for i in some if i['number'] > after and i.get('user')]
        if len(some) < 100 or some[-1]['number'] <= after: return sorted(found)[:MOST_ISSUES]
        page += 1

def main():
    if '--folder' in sys.argv:
        new, last = [], None
        for n, path in enumerate(sorted(glob.glob(os.path.join(sys.argv[sys.argv.index('--folder') + 1], '*.json')))):
            x = load(path); new.append((n, x['user'], x['title'], x['body']))
    else:
        last = load(LAST, {'issue': 0})['issue']; new = issues(last)
    good = []
    for n, user, title, body in new:
        if not TITLE.fullmatch(title or ''): continue      # somebody wrote to us
        try: good.append((user, read(body)))
        except ValueError as e: print('refused', n, e if type(e) is ValueError else 'not JSON')
    added = take(good)
    list_shared()
    if new and last is not None: write(LAST, {'issue': new[-1][0]})
    print(f'{len(new)} new issues, {len(good)} taken, {added} new fingerprints of themes')

if __name__ == '__main__': main()
