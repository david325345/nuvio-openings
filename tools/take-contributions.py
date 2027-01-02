"""Puts what viewers sent into the database.
  python3 tools/take-contributions.py            what is new among the repository's issues and in the inbox (on GitHub)
  python3 tools/take-contributions.py --folder F files F/*.json: {"user": 1, "body": "…"}, for trying it out

A viewer's Nuvio opens an issue with a JSON block, `Opening: <show> S01E02`, and closes it. Whatever they
write is only data here: every number is checked and nothing of it is run or copied as it is.

votes/<show>.json     who said what, one voice for each GitHub account. The times most of them agree on go to
data/shared/<show>.json, together with openings learned from episodes. When two disagree, there are none
                      until a third one decides. "None" is a voice too: the time doesn't fit.
data/mal/<id>.json    gets fingerprints of AnimeThemes' sounds that were missing.
data/added.json       when viewers last added an episode to each show.
credits               the closing credits of a film or an episode, seen in the picture: every part of them, or none at all, and the
                      number of the rule that found them. The newest rule counts. A time that doesn't fit stays
                      in the file as `wrongCredits`, so that no Nuvio finds it again by the same rule. With
                      CREDITS_FROM_ALL off they are taken only from the account the repository belongs to.
byHand                times a viewer set by hand in the player: {"opening": […], "ending": […], "recap": […]}, or "credits" of a film, each with its
                      parts, as an ending has more of them around a scene. They are kept apart from what Nuvio measured and
                      go before it: whoever sets one has seen that nothing or something wrong is there. No parts take the
                      viewer's own back, and who says that one doesn't fit is a voice against it. In data/ the file has them in
                      the usual places, with how many viewers set each in `byHand`.
data/marked.json      all of them for the page, the newest first.
without               ["opening"] when a viewer says that a season has none, [] when they take that back. Nuvio then stops offering to mark one.
                      It is sent as episode 1, whichever episode played, so that everybody has one voice for a season.
withoutEpisode        the same about one episode, sent as that one.
votes/without.json    who said so; of those without an account in votes/without-anonymous.json. In data/ the show's file has how many
                      they are, by season ("2") and by episode ("2:7"). Nuvio believes two. The two aren't added up, for one viewer can
                      say both. Where an opening is known, in the season or in that episode, nobody is asked.
endingSeen            true when the ending is the file's own chapter and Nuvio looked at the pictures before it: some chapters stand a few
                      cards late, and `ending` begins with the first card then. Such a voice goes before those who only read the chapter.
                      In data/ the file has it too, so that nobody has to look again.
recap                 where an episode's recap is, by the file's own chapters or Plex. Like the opening and the ending, one voice each.
data/recaps/          how a recap sounds, a file for each episode: in another release of the episode it is found by that.
                      Who sends another one without an account replaces the own one, and who takes the recap set by hand back takes it along.
                      A show's file says in `recaps` which episodes have one, so that Nuvio asks for nothing in vain.
from                  {voice: "android"} of a file: what sent it, when it said so. Fingerprints have it as well, each its own. In data/ a file
                      has a list, ["android"]. So have times that don't fit, those set by hand and seasons without an opening. tools/sent-from.py picks it all out. Most of what came before January 2027 doesn't say it.
openings, prints      how openings learned from episodes sound: ShazamKit's fingerprints, and all of them as Themeprint has them (prints.py).
                      It is the same with the sounds of a recap. votes/anonymous has each only as it came.
when                  {voice: "2027-01-01T12:32Z"} of a file: when what the voice says of it now was taken, not when it was sent: GitHub may
                      have slept for hours. Saying the same again changes nothing. In data/ a file has the newest one. Fingerprints,
                      recaps and seasons without an opening have their own. Those from before January 2027 come from the history here.
votes/refused.json    times viewers said don't fit, as they were, with who told them: to look into what went wrong.
                      They decide nothing. Of those without an account in votes/refused-anonymous.json.
votes/looks/<show>-<size>.txt   with refused credits, what the rule saw in the pictures: JSON, raw deflate, Base64.
data/refused.json     the same for the page, without who said it: how many did, and whether another time is there now.
data/titles.json      what the page calls shows that aren't in data/index.json: series and films outside anime.
votes/last.json       the last issue taken, and the last number from the inbox.

Those without an account send to an inbox at Cloudflare (cloudflare/worker.js), and what they say is kept
apart, so that all of it can go without touching the rest: votes/anonymous and data/anonymous. A voice there
is a number that only the inbox can tell the sender of; when it blocks one, their voices go from here as well."""
import base64, collections, datetime, glob, hashlib, json, os, re, sys, urllib.error, urllib.request
from prints import SHAZAM, as_sent, for_file, format_of, format_of_sound
from anime_file import ADDED, add_news, cinemeta, DATA, INDEX, MAL, ROOT, ask, audios, compose, load, save_index, show_numbers, write

VOTES = os.path.join(ROOT, 'votes'); LAST = os.path.join(VOTES, 'last.json'); TITLES = os.path.join(DATA, 'titles.json')
TITLE = re.compile(r'Opening: (?:mal-|tt)\d+ S\d+E\d+'); BLOCK = re.compile(r'^```json\s*\n(.*)\n```\s*$', re.S | re.M)
SHOW = re.compile(r'mal-[1-9]\d{0,6}|tt\d{5,10}')
LINK = re.compile(r'https://a\.animethemes\.moe/[\w.-]+\.ogg')
REFUSED = os.path.join(DATA, 'refused.json'); MOST_REFUSED, MOST_LOOKS = 2000, 300      # the newest ones are kept
MARKED = os.path.join(DATA, 'marked.json'); MOST_MARKED = 5000
MOST_SOUNDS, MOST_FILES, MOST_NAMES, MOST_ISSUES = 4, 5000, 5, 1000      # learned openings of a season in one language, files of a show, names of a file, issues at a time
FASTEST = 150_000_000      # bits a second: more than any disc plays, so it isn't one episode's size
LONGEST = {'opening': 180, 'ending': 240, 'recap': 300}
# From this length on it is a film, which ends with a whole song.
FILM, LONGEST_OF_FILM = 40 * 60, {**LONGEST, 'ending': 480}
# Whose credits are taken: False only the account's the repository belongs to, True everybody's.
CREDITS_FROM_ALL = True
# The rule of the newest Nuvio (FilmCredits.rule). What claims a higher one counts as this one, so that nobody's made-up number beats everybody else's.
NEWEST_RULE = 9
# The kinds of devices that say what they are.
PLATFORMS = ('android', 'tvos')
MOST_PARTS, SHORTEST_PART, LONGEST_CREDITS = 12, 1, 45 * 60      # of credits
RECAPS = os.path.join(DATA, 'recaps'); MOST_RECAPS, LEAST_OF_RECAP = 2, 20      # sounds of one episode in one language, seconds of it heard
WITH_CREDITS = 10 * 60       # a shorter video has none
SAME_CREDITS = 5             # seconds: they are found on single pictures, not on every one
MARKS, AT_THE_BEGINNING = ('opening', 'ending', 'recap', 'credits'), ('opening', 'recap'); LONGEST_MARK, SAME_MARKS = {'opening': 5 * 60, 'recap': 10 * 60}, 3      # by hand: seconds, and two people don't stop at the same one
IDS = {'imdb': re.compile(r'tt\d{5,10}'), **{k: re.compile(r'[1-9]\d{0,9}') for k in ('mal', 'anilist', 'anidb', 'kitsu', 'tmdb', 'tvdb')}}

def clock(): return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
def number(x, low, high): return isinstance(x, (int, float)) and not isinstance(x, bool) and low <= x <= high
def whole(x, low, high): return isinstance(x, int) and number(x, low, high)

def times(x, duration, longest, shortest=5):
    """Start and end in seconds, or None when they can't be an opening's or an ending's."""
    if not isinstance(x, dict) or not number(x.get('start'), 0, duration) or not number(x.get('end'), 0, duration + 1): return None
    return {'start': round(x['start'], 2), 'end': round(x['end'], 2)} if shortest <= x['end'] - x['start'] <= longest else None

def closing(x, duration):
    """The closing credits of a film or an episode: {'rule': 6, 'parts': [{'start': …, 'end': …}]}, without parts when it has none, or None when that can't be."""
    if not isinstance(x, dict) or not whole(x.get('rule'), 1, 10_000) or not isinstance(x.get('parts'), list) or len(x['parts']) > MOST_PARTS or duration < WITH_CREDITS: return None
    parts = [times(p, duration, LONGEST_CREDITS, SHORTEST_PART) for p in x['parts']]
    if None in parts or any(a['end'] > b['start'] for a, b in zip(parts, parts[1:])) or parts and parts[0]['start'] < duration / 2: return None
    return {'rule': min(x['rule'], NEWEST_RULE), 'parts': parts}

def marks(x, duration):
    """What a viewer set by hand: {'ending': [{'start': …, 'end': …}, …]}, without parts what is taken back."""
    good = {}
    for kind in MARKS:
        if not isinstance(x, dict) or not isinstance(x.get(kind), list) or len(x[kind]) > (1 if kind in AT_THE_BEGINNING else MOST_PARTS): continue
        parts = [times(p, duration, LONGEST_MARK.get(kind, LONGEST_CREDITS), 5 if len(x[kind]) == 1 else SHORTEST_PART) for p in x[kind]]
        if None in parts or any(a['end'] > b['start'] for a, b in zip(parts, parts[1:])): continue
        # An opening and a recap are in the first half, what comes at the end in the second one.
        if not parts or (parts[0]['start'] < duration / 2) == (kind in AT_THE_BEGINNING): good[kind] = parts
    return good

def like(kind):
    """An ending seen in the picture, or with a scene in it, is called credits too."""
    return {'ending', 'credits'} if kind in ('ending', 'credits') else {kind}

def refusals(x, duration):
    """What a viewer said doesn't fit: the wrong times, who told them, where in the video the viewer was."""
    good = []
    for r in (x if isinstance(x, list) else [])[:10]:
        if not isinstance(r, dict) or r.get('kind') not in ('opening', 'ending', 'recap', 'preview', 'credits'): continue
        t = times(r, duration, LONGEST_CREDITS, 0)
        if not t or not isinstance(r.get('source'), str) or not re.fullmatch(r'[a-z-]{2,20}', r['source']): continue
        good.append({'kind': r['kind'], **t, 'source': r['source'], **({'at': round(r['at'], 2)} if number(r.get('at'), 0, duration + 60) else {}),
                     **({'basis': r['basis']} if isinstance(r.get('basis'), str) and re.fullmatch(r'[a-z-]{2,30}', r['basis']) else {}),
                     **({'engine': r['engine']} if isinstance(r.get('engine'), str) and re.fullmatch(r'[A-Za-z0-9-]{2,20}', r['engine']) else {})})
    return good

def looks_of(r): return os.path.join(VOTES, 'looks', f"{r['show']}-{r.get('size') or round(r['duration'])}.txt")

def keep_refused(contributions, anonymous, removed):
    """Who said it again says it once; who found or sent the same time later takes it back."""
    place = os.path.join(VOTES, 'refused-anonymous.json' if anonymous else 'refused.json'); old = load(place, [])
    all = [r for r in old if r['by'] not in removed]; now = clock()
    for user, x in contributions:
        size = x['size'] if whole(x.get('size'), 1_000_000, int(FASTEST / 8 * x['duration'])) else None
        about = {'show': x['show'], 'season': x['season'], 'episode': x['episode'], 'duration': x['duration'], **({'size': size} if size else {})}
        new = refusals(x.get('refused'), x['duration']); set_now = marks(x.get('byHand'), x['duration'])
        # What was there when another time was set by hand goes with that one.
        new = [{**n, 'marked': True} if any(set_now.get(k) for k in like(n['kind'])) else n for n in new]
        credits = closing(x.get('credits'), x['duration']); told = {'credits': credits['parts'] if credits else [], **{k: [t] for k in LONGEST if (t := times(x.get(k), x['duration'], LONGEST_CREDITS))}}
        def gone(r):
            if r['by'] != str(user) or any(r.get(k) != about.get(k) for k in ('show', 'season', 'episode', 'size')) or abs(r['duration'] - x['duration']) >= 1: return False
            if r.get('marked') and set_now.keys() & like(r['kind']): return True
            return any(alike(r, t, SAME_CREDITS) for t in told.get(r['kind'], [])) or any(r['kind'] == n['kind'] and alike(r, n, SAME_CREDITS) for n in new)
        app = x['app'] if isinstance(x.get('app'), str) and re.fullmatch(r'[0-9.]{1,12}', x['app']) else None; sent_from = platform(x)
        rule = refused['rule'] if (refused := closing(x.get('refusedCredits'), x['duration'])) else None
        looks = x['looks'] if new and rule and isinstance(x.get('looks'), str) and re.fullmatch(r'[A-Za-z0-9+/]{20,60000}={0,2}', x['looks']) else None
        if looks:
            kept = looks_of({**about, 'size': size}); os.makedirs(os.path.dirname(kept), exist_ok=True)
            with open(kept, 'w') as f: f.write(looks + '\n')
        all = [r for r in all if not gone(r)] + [{'by': str(user), 'when': now, **about, **n, **({'app': app} if app else {}), **({'from': sent_from} if sent_from else {}), **({'rule': rule} if rule and n['source'] == 'picture' else {})} for n in new]
    all = all[-MOST_REFUSED:]
    if all != old: write(place, all)

def also_from(group, one):
    if of := sorted({*group.get('from', []), *one.get('from', [])}): group['from'] = of

def list_refused():
    """data/refused.json: for the page and for whoever looks into it. A voice is nobody's name, but it doesn't belong there either."""
    groups = []
    for r in load(os.path.join(VOTES, 'refused.json'), []) + load(os.path.join(VOTES, 'refused-anonymous.json'), []):
        r = {k: v for k, v in r.items() if k not in ('by', 'marked', 'from')} | ({'from': [r['from']]} if r.get('from') else {})
        same_one = lambda g: all(g.get(k) == r.get(k) for k in ('show', 'season', 'episode', 'size', 'kind')) and abs(g['duration'] - r['duration']) < 1 and alike(g, r, SAME_CREDITS)
        if g := next((g for g in groups if same_one(g)), None): g['times'] += 1; g['when'] = max(g['when'], r['when']); also_from(g, r)
        else: groups.append({**r, 'times': 1})
    for g in groups:
        # Something else is there by now: put right.
        for kind in ('shared', 'anonymous'):
            for f in load(os.path.join(DATA, kind, g['show'] + '.json'), {'files': []})['files']:
                if (f['season'], f['episode'], f.get('size')) != (g['season'], g['episode'], g.get('size')) or abs(f['duration'] - g['duration']) >= 1: continue
                at = {'credits': f.get('credits', {}).get('parts', []), **{k: [f[k]] for k in LONGEST if f.get(k)}}
                # Set by hand, an ending with a scene in it is where credits are.
                there = at.get(g['kind']) or (next((at[k] for k in ('credits', 'ending') if at.get(k)), []) if g['kind'] not in AT_THE_BEGINNING and f.get('byHand', {}).keys() & like(g['kind']) else [])
                if there and not any(alike(g, t, SAME_CREDITS) for t in there): g['now'] = {k: there[0][k] for k in ('start', 'end')}
    groups.sort(key=lambda g: (g['when'], g['show']), reverse=True)
    # What the rule saw is of use while the credits don't fit, and only so many of them are kept.
    of_use = [looks_of(g) for g in groups if 'rule' in g][:MOST_LOOKS]
    for path in glob.glob(os.path.join(VOTES, 'looks', '*.txt')):
        if path not in of_use: os.remove(path)
    if groups != load(REFUSED, []): write(REFUSED, groups)

def list_marked():
    """data/marked.json: what viewers set by hand, all of it, also where two don't agree."""
    groups = []
    for folder in (VOTES, os.path.join(VOTES, 'anonymous')):
        for path in sorted(glob.glob(os.path.join(folder, '*.json'))):
            show = os.path.basename(path)[:-5]
            if not SHOW.fullmatch(show): continue
            for f in votes_of(path)['files']:
                about = {'show': show, **{k: f[k] for k in ('season', 'episode', 'duration', 'size') if k in f}}
                for kind, by in f.get('byHand', {}).items():
                    for voice, v in by.items():
                        if not v.get('parts'): continue
                        sent_from = {'from': [f['from'][voice]]} if f.get('from', {}).get(voice) else {}
                        same_one = lambda g: all(g.get(k) == about.get(k) for k in ('show', 'season', 'episode', 'size')) and g['kind'] == kind and abs(g['duration'] - f['duration']) < 1 and same_marks(g, v)
                        if g := next((g for g in groups if same_one(g)), None): g['times'] += 1; g['when'] = max(g['when'], v['when']); also_from(g, sent_from)
                        else: groups.append({**about, 'kind': kind, 'parts': v['parts'], 'times': 1, 'when': v['when'], **sent_from})
    groups.sort(key=lambda g: (g['when'], g['show'], g['season'], g['episode']), reverse=True); groups = groups[:MOST_MARKED]
    if groups != load(MARKED, []): write(MARKED, groups)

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

def platform(x):
    """What sent it. The first Nuvio for Android that shares (Nuvio + IPTV 1.2.1) says only its own name."""
    if x.get('platform') in PLATFORMS: return x['platform']
    return 'android' if isinstance(x.get('app'), str) and x['app'].startswith('Nuvio + IPTV') else None

def signature(x):
    if not isinstance(x, str) or not 100 < len(x) < 400_000: return False
    try: base64.b64decode(x, validate=True); return format_of(x) is not None
    except ValueError: return False

def learned(x, duration):
    """The opening's own part of the episode, with its fingerprint."""
    if not isinstance(x, dict) or not isinstance(x.get('pieces'), list) or not 1 <= len(x['pieces']) <= 12: return None
    opening = times(x.get('opening'), duration, LONGEST['opening'])
    if not opening or not whole(x.get('episode'), 1, 5000): return None
    pieces = []
    for p in x['pieces']:
        if not isinstance(p, dict) or not number(p.get('start'), -1, duration) or not number(p.get('duration'), 1, 600) or not signature(p.get('signature')): return None
        pieces.append({'start': max(0, p['start']), 'duration': p['duration'], 'signature': p['signature']})
    # A part of it would take the place of a whole one.
    heard = sum(max(0, min(p['start'] + p['duration'], opening['end']) - max(p['start'], opening['start'])) for p in pieces)
    sound = {'episode': x['episode'], 'pieces': pieces, 'opening': opening}
    return sound if heard >= .9 * (opening['end'] - opening['start']) and format_of_sound(sound) else None

def recap_sound(x, duration):
    """How an episode's recap sounds. A part of it is enough: the times say how much comes before and after that."""
    if not isinstance(x, dict) or not isinstance(x.get('pieces'), list) or not 1 <= len(x['pieces']) <= 3 or not whole(x.get('episode'), 1, 5000): return None
    recap, pieces = in_first_half(times(x.get('opening'), duration, LONGEST['recap'], 10), duration), []
    for p in x['pieces']:
        if not isinstance(p, dict) or not number(p.get('start'), -1, duration) or not number(p.get('duration'), 5, 120) or not signature(p.get('signature')): return None
        pieces.append({'start': max(0, p['start']), 'duration': p['duration'], 'signature': p['signature']})
    if not recap: return None
    heard = sum(max(0, min(p['start'] + p['duration'], recap['end']) - max(p['start'], recap['start'])) for p in pieces)
    sound = {'episode': x['episode'], 'pieces': pieces, 'opening': recap}
    return sound if heard >= min(LEAST_OF_RECAP, .5 * (recap['end'] - recap['start'])) and format_of_sound(sound) else None

def in_first_half(t, duration): return t if t and t['end'] <= duration / 2 else None

def name_of(sound): return hashlib.sha256(''.join(p['signature'] for p in sound['pieces']).encode()).hexdigest()[:12]

def recaps_of(told_in, show, season, episode): return os.path.join(RECAPS, told_in, f'{show}-{season}-{episode}.json')

def keep_recaps(told_in, show, new, voices, removed):
    """Puts recaps' sounds in their files, and takes out those whose voice is gone. What the show's file says of them: the episodes and languages."""
    known = voices.setdefault('recaps', []); touched = {(r['season'], r['episode']) for r in known if r.get('by') in removed}
    gone = {r['name'] for r in known if r.get('by') in removed}; voices['recaps'] = known = [r for r in known if r.get('by') not in removed]
    taken, new = new, []
    for one in taken:
        at = (one['season'], one['episode']); touched.add(at)
        if one.get('by'):
            own = lambda r: r.get('by') == one['by'] and (r['season'], r['episode']) == at and (not one['sound'] or r.get('language') == one.get('language'))
            gone |= {r['name'] for r in known if own(r)}; voices['recaps'] = known = [r for r in known if not own(r)]; new = [n for n in new if not own(n)]
        if one['sound']: new.append(one)
    for season, episode in sorted(touched):
        path = recaps_of(told_in, show, season, episode); sounds = [s for s in as_sent(load(path, {}), 'sounds') if name_of(s['sound']) not in gone]
        for one in new:
            if (one['season'], one['episode']) != (season, episode): continue
            alike = [s for s in sounds if (s.get('language'), format_of_sound(s['sound'])) == (one.get('language'), format_of_sound(one['sound']))]
            if len(alike) >= MOST_RECAPS or name_of(one['sound']) in [name_of(s['sound']) for s in sounds]: continue
            sounds.append({k: v for k, v in one.items() if k in ('language', 'from', 'when', 'sound')})
            known.append({**{k: v for k, v in one.items() if k != 'sound'}, 'name': name_of(one['sound'])})
        if sounds: os.makedirs(os.path.dirname(path), exist_ok=True); write(path, {'format': 1, **for_file(sounds, 'sounds', MOST_RECAPS, lambda s: s.get('language'))})
        elif os.path.exists(path): os.remove(path)
    if not known: voices.pop('recaps', None)
    return [{'season': s, 'episode': e, **({'language': l} if l else {})} for s, e, l in sorted({(r['season'], r['episode'], r.get('language') or '') for r in known})]

def read(body):
    block = BLOCK.search((body or '').replace('\r\n', '\n'))
    if not block: raise ValueError('no data')
    try: return checked(json.loads(block[1], parse_constant=lambda name: None))
    except RecursionError: raise ValueError('not data') from None

def checked(x):
    if not isinstance(x, dict) or x.get('format') != 1 or not isinstance(x.get('show'), str) or not SHOW.fullmatch(x['show']): raise ValueError('not a show')
    if not whole(x.get('season'), 1, 200) or not whole(x.get('episode'), 1, 5000) or not number(x.get('duration'), 60, 6 * 3600): raise ValueError('not an episode')
    return x

def same(file, x, size, own):
    """The same file has the same size and length, or without the size its exact length and its tracks."""
    if (file['season'], file['episode']) != (x['season'], x['episode']): return False
    if size or file.get('size'): return file.get('size') == size and abs(file['duration'] - x['duration']) < 1
    return bool(own) and file.get('tracks') == own and abs(file['duration'] - x['duration']) < 0.05

def drop_pack_sizes(files):
    """Some add-ons tell how big the whole pack is for each of its episodes. Then files of different length have the same size."""
    of = collections.defaultdict(list)
    for f in files:
        if f.get('size'): of[f['size']].append(f)
    for size, them in of.items():
        lengths = [f['duration'] for f in them]
        if size * 8 / max(lengths) > FASTEST or len({(f['season'], f['episode']) for f in them}) > 1 and max(lengths) - min(lengths) >= 1:
            for f in them: del f['size']

def called(file, x, name, own):
    """The same name, length and sounds: some add-ons only say about how big a file is."""
    sounds = [t['audio'] for t in (file.get('tracks'), own) if t]
    return (file['season'], file['episode']) == (x['season'], x['episode']) and name in file.get('names', {}) and abs(file['duration'] - x['duration']) < 1 and (len(sounds) < 2 or sounds[0] == sounds[1])

def alike(a, b, within=1): return a is b if None in (a, b) else abs(a['start'] - b['start']) < within and abs(a['end'] - b['end']) < within

def agreed(votes):
    """The times most viewers sent. Within a second it is the same; an even split decides nothing."""
    groups = []
    for v in votes:
        for g in groups:
            if alike(g[0], v): g.append(v); break
        else: groups.append([v])
    groups.sort(key=len, reverse=True)
    return groups[0][0] if groups and (len(groups) == 1 or len(groups[0]) > len(groups[1])) else None

def agreed_ending(votes):
    """Those who looked where a chapter's ending begins know it better than those who only read the chapter. Who says it doesn't fit counts as well."""
    return agreed([v for v in votes if v is None or v.get('seen')] if any(v and v.get('seen') for v in votes) else votes)

def agreed_credits(votes):
    """What the newest rule says of the credits, and what it is wrong about: {'credits': …, 'wrongCredits': …}, each only when there is one."""
    if not votes: return {}
    newest = max(v['rule'] for v in votes); groups = []
    for v in votes:
        if v['rule'] != newest: continue
        for g in groups:
            if g[0].get('wrong') == v.get('wrong') and len(g[0]['parts']) == len(v['parts']) and all(alike(a, b, SAME_CREDITS) for a, b in zip(g[0]['parts'], v['parts'])): g.append(v); break
        else: groups.append([v])
    groups.sort(key=len, reverse=True)
    if len(groups) > 1 and len(groups[0]) == len(groups[1]): return {}
    best = groups[0][0]; return {'wrongCredits' if best.get('wrong') else 'credits': {'rule': newest, 'parts': best['parts']}}

def same_marks(a, b): return len(a['parts']) == len(b['parts']) and all(alike(p, q, SAME_MARKS) for p, q in zip(a['parts'], b['parts']))

def agreed_marks(votes):
    """What most of those who set it by hand say, and how many they are; (None, 0) when they are even or most say it doesn't fit."""
    groups = []
    for v in votes:
        for g in groups:
            if same_marks(g[0], v): g.append(v); break
        else: groups.append([v])
    groups.sort(key=len, reverse=True)
    if not groups or len(groups) > 1 and len(groups[0]) == len(groups[1]) or not groups[0][0]['parts']: return None, 0
    return groups[0][0]['parts'], len(groups[0])

def with_marks(best, f):
    """The times of a file with those set by hand in the place of the others. Any Nuvio reads them there."""
    count = {}
    for kind, by in f.get('byHand', {}).items():
        parts, n = agreed_marks(list(by.values()))
        if not parts: continue
        count[kind] = n
        if kind in AT_THE_BEGINNING: best[kind] = parts[0]; continue
        for k in ('ending', 'credits', 'wrongCredits'): best.pop(k, None)
        if kind == 'ending' and len(parts) == 1: best['ending'] = parts[0]
        else: best['credits'] = {'rule': NEWEST_RULE, 'parts': parts}
    return {**best, **({'byHand': count} if count else {})}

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

def votes_of(place):
    """What was said about a show. Openings are there only of those without an account, so that they can go with their voice."""
    x = load(place, [])
    return x if isinstance(x, dict) else {'files': x, 'openings': []}

def words(f, voice):
    """All that one voice says of a file, to see whether that has changed."""
    return {**{kind: f[kind][voice] for kind in ('opening', 'ending', 'recap', 'credits') if voice in f.get(kind, {})},
            **{f'{kind} by hand': by[voice]['parts'] for kind, by in f.get('byHand', {}).items() if voice in by}}

def has_voices(f): return bool(f['opening'] or f['ending'] or f.get('recap') or f.get('credits') or f.get('byHand'))

def tidy_marks(f):
    if left := {kind: by for kind, by in f.get('byHand', {}).items() if by}: f['byHand'] = left
    else: f.pop('byHand', None)

def keep_without(anonymous, contributions, removed):
    """Who says that a season or an episode has no opening: {show: {"2" or "2:7": {voice: {'from': what sent it, 'when': …}}}}."""
    place = os.path.join(VOTES, 'without-anonymous.json' if anonymous else 'without.json'); old = load(place, {})
    now = {show: {season: {v: dict(of[v]) for v in of if v not in removed} for season, of in seasons.items()} for show, seasons in old.items()}
    for user, x in contributions:
        for told, where in (('without', str(x['season'])), ('withoutEpisode', f"{x['season']}:{x['episode']}")):
            if not isinstance(x.get(told), list): continue
            of = now.setdefault(x['show'], {}).setdefault(where, {})
            if 'opening' in x[told]: of[str(user)] = {**({'from': sent_from} if (sent_from := platform(x)) else {}), 'when': of.get(str(user), {}).get('when') or clock()}
            else: of.pop(str(user), None)
    now = {show: left for show, seasons in sorted(now.items()) if (left := {season: dict(sorted(of.items())) for season, of in sorted(seasons.items()) if of})}
    if now != old: write(place, now)
    return now, {show for show in old.keys() | now.keys() if old.get(show) != now.get(show)}

def silence(voices, votes, folder):
    """Takes back everything these voices said."""
    for path in glob.glob(os.path.join(folder, '*.json')):
        show, x = os.path.basename(path)[:-5], None
        x = votes.get(show) or votes_of(path)
        if not any(v in voices for f in x['files'] for of in (f['opening'], f['ending'], f.get('recap', {}), f.get('credits', {}), *f.get('byHand', {}).values()) for v in of) and not any(o['by'] in voices for o in x['openings'] + x.get('recaps', [])): continue
        for f in x['files']:
            for of in (f['opening'], f['ending'], f.get('recap', {}), f.get('credits', {}), f.get('ids', {}), f.get('from', {}), f.get('when', {}), *f.get('byHand', {}).values()):
                for v in voices & of.keys(): del of[v]
            tidy_marks(f)
            if not f.get('from', True): del f['from']
            f['names'] = {n: left for n, of in f.get('names', {}).items() if (left := [v for v in of if v not in voices])}
        votes[show] = {'files': [f for f in x['files'] if has_voices(f)], 'openings': [o for o in x['openings'] if o['by'] not in voices], **({'recaps': x['recaps']} if x.get('recaps') else {})}

def take(contributions, anonymous=False, removed=()):
    """(number of the GitHub account or voice, contribution) of each, already checked."""
    said_in, told_in, others_in = (os.path.join(VOTES, 'anonymous'), 'anonymous', 'shared') if anonymous else (VOTES, 'shared', 'anonymous')
    votes, openings, recaps, themes, now = {}, {}, collections.defaultdict(list), collections.defaultdict(dict), clock()
    if removed: silence(set(removed), votes, said_in)
    without, changed = keep_without(anonymous, contributions, removed)
    for show in changed: votes.setdefault(show, votes_of(os.path.join(said_in, show + '.json')))
    for user, x in contributions:
        show, duration, sent_from = x['show'], x['duration'], platform(x)
        size, own = x['size'] if whole(x.get('size'), 1_000_000, int(FASTEST / 8 * duration)) else None, tracks(x.get('tracks'))
        name = x['nameHash'] if isinstance(x.get('nameHash'), str) and re.fullmatch(r'[0-9a-f]{64}', x['nameHash']) else None
        if show not in votes: votes[show] = votes_of(os.path.join(said_in, show + '.json'))
        files = votes[show]['files']
        # A time set by hand that doesn't fit is a voice against that one, not against what Nuvio measured.
        by_hand, against = marks(x.get('byHand'), duration), {r['kind'] for r in refusals(x.get('refused'), duration) if r['source'] in ('by-hand', 'by-hand-anonymous')}
        wrong = [k for k in x['wrong'] if k not in against] if isinstance(x.get('wrong'), list) else []
        said = {kind: t for kind, longest in (LONGEST if duration < FILM else LONGEST_OF_FILM).items() if (t := (in_first_half if kind == 'recap' else lambda t, _: t)(times(x.get(kind), duration, longest), duration)) or kind in wrong}
        if x.get('endingSeen') is True and said.get('ending') and x['ending'].get('source') == 'chapters': said['ending'] = {**said['ending'], 'seen': True}
        seen = None
        if CREDITS_FROM_ALL or not anonymous and str(user) == os.environ.get('GITHUB_REPOSITORY_OWNER_ID'):
            seen = closing(x.get('credits'), duration)
            if not seen and 'credits' in wrong and (refused := closing(x.get('refusedCredits'), duration)): seen = {**refused, 'wrong': True}
        if (said or seen or by_hand or against) and (size or own or name):
            file = next((f for f in files if same(f, x, size, own)), None) or next((f for f in files if name and called(f, x, name, own)), None)
            if not file and (any(said.values()) or seen or any(by_hand.values())) and len(files) < MOST_FILES:
                file = {'season': x['season'], 'episode': x['episode'], 'duration': duration, 'opening': {}, 'ending': {}, **({'size': size} if size else {}), **({'tracks': own} if own else {})}
                files.append(file)
            if file:
                before = words(file, str(user))
                for kind, t in said.items(): file.setdefault(kind, {})[str(user)] = t
                if seen: file.setdefault('credits', {})[str(user)] = seen
                for kind in MARKS:
                    of = file.setdefault('byHand', {}).setdefault(kind, {})
                    if by_hand.get(kind): of[str(user)] = {'parts': by_hand[kind], 'when': now}
                    elif kind in by_hand: of.pop(str(user), None)
                    elif of and against & like(kind): of[str(user)] = {'parts': [], 'when': now}
                tidy_marks(file)
                if not has_voices(file): files.remove(file); file = None
            if file:
                file.setdefault('ids', {})[str(user)] = ids(x.get('ids'), show)
                if sent_from: file.setdefault('from', {})[str(user)] = sent_from
                if words(file, str(user)) != before or str(user) not in file.get('when', {}): file.setdefault('when', {})[str(user)] = now
                if name:
                    # The name each account has for it, so nobody can fill it with names.
                    for others in file.setdefault('names', {}).values():
                        if str(user) in others: others.remove(str(user))
                    file['names'].setdefault(name, []).append(str(user))
                    file['names'] = {n: of for n, of in file['names'].items() if of}
        sound = learned(x.get('learned'), duration)
        language = x.get('audioLanguage')      # a dub can have a song of its own
        known_as = {'language': language} if isinstance(language, str) and re.fullmatch(r'[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*', language) else {}
        if sent_from: known_as['from'] = sent_from
        known_as['when'] = now
        if sound: openings.setdefault(show, []).append({'season': x['season'], 'sound': sound, **known_as, **({'by': str(user)} if anonymous else {})})
        if sound := recap_sound(x.get('recapSound'), duration): recaps[show].append({'season': x['season'], 'episode': x['episode'], 'sound': sound, **known_as, **({'by': str(user)} if anonymous else {})})
        elif anonymous and by_hand.get('recap') == []: recaps[show].append({'season': x['season'], 'episode': x['episode'], 'sound': None, 'by': str(user)})
        # AnimeThemes' own sounds are for everybody, so only accounts bring them; the weekly run finds the rest. All of them are in ShazamKit's format.
        if show.startswith('mal-') and not anonymous:
            for t in (x.get('themes') if isinstance(x.get('themes'), list) else [])[:20]:
                if isinstance(t, dict) and isinstance(t.get('link'), str) and LINK.fullmatch(t['link']) and number(t.get('seconds'), 5, 600) and signature(t.get('signature')) and format_of(t['signature']) == SHAZAM:
                    themes[int(show[4:])].setdefault(t['link'], {'signature': t['signature'], 'seconds': t['seconds'], 'soundFrom': 'viewer'})
    news = []
    for show, voices in votes.items():
        files = voices['files']; drop_pack_sizes(files); place = os.path.join(DATA, told_in, show + '.json'); old = load(place, {'format': 1, 'files': [], 'openings': []})
        heard = voices['openings'] if anonymous else as_sent(old, 'openings')
        for one in openings.get(show, []):
            kind = lambda o: (o['season'], o.get('language'), format_of_sound(o['sound']))
            of = [o for o in heard if kind(o) == kind(one)]
            if len(of) < MOST_SOUNDS and one['sound']['episode'] not in [o['sound']['episode'] for o in of]: heard.append(one)
        new = {'format': 1, 'files': [], **for_file([{k: v for k, v in o.items() if k != 'by'} for o in heard], 'openings', MOST_SOUNDS, lambda o: (o['season'], o.get('language')))}
        # The tables' numbers come first, viewers' where those have none.
        ours = show_numbers(show, {'files': files, 'openings': heard}); new.update(ours)
        if numbers := {**(known(files) or (not anonymous and old.get('ids')) or {}), **ours.get('ids', {})}: new['ids'] = numbers
        if not anonymous: voices = {**voices, 'recaps': list(old.get('recaps', []))}
        if with_recap := keep_recaps(told_in, show, recaps[show], voices, set(removed)): new['recaps'] = with_recap
        for f in sorted(files, key=lambda f: (f['season'], f['episode'], f.get('size') or 0, f['duration'])):
            best = {**{kind: b for kind in LONGEST if (b := (agreed_ending if kind == 'ending' else agreed)(list(f.get(kind, {}).values())))}, **agreed_credits(list(f.get('credits', {}).values()))}; best = with_marks(best, f)
            if (best.get('ending') or {}).get('seen'): best.update(ending={k: v for k, v in best['ending'].items() if k != 'seen'}, endingSeen=True)
            names = sorted(f.get('names', {}), key=lambda n: (-len(f['names'][n]), n))[:MOST_NAMES]
            if best: new['files'].append({**{k: v for k, v in f.items() if k not in LONGEST and k not in ('ids', 'names', 'credits', 'byHand', 'from', 'when')}, **({'names': names} if names else {}),
                                          **({'from': sorted(set(f['from'].values()))} if f.get('from') else {}), **({'when': max(f['when'].values())} if f.get('when') else {}), **best})
        with_opening = {str(x['season']) for x in [f for f in new['files'] if f.get('opening')] + heard} | {f"{f['season']}:{f['episode']}" for f in new['files'] if f.get('opening')}
        if none := {where: len(of) for where, of in without.get(show, {}).items() if where not in with_opening}: new['without'] = none
        said = os.path.join(said_in, show + '.json')
        if files or anonymous and (heard or voices.get('recaps')): write(said, voices if anonymous else files)
        elif anonymous and os.path.exists(said): os.remove(said)
        if new['files'] or heard or new.get('recaps') or none or not anonymous:
            if new != old: write(place, new)
        elif os.path.exists(place): os.remove(place)
        had, has = ({(f['season'], f['episode']) for f in x['files']} for x in (old, new))
        # The page doesn't tell the two kinds apart, so an episode is new only once.
        had |= {(f['season'], f['episode']) for f in load(os.path.join(DATA, others_in, show + '.json'), {'files': []})['files']}
        for season in sorted({s for s, _ in has - had}): news.append({'show': show, 'season': season, 'episodes': sorted(e for s, e in has if s == season)})
    add_news('viewers', news)
    # When viewers last added an episode to each show, for the page's order; data/news.json forgets the older ones.
    if news: write(ADDED, {**load(ADDED, {}), **{n['show']: clock() for n in news}})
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

def only_without(x): return 'without' in x and not (x['files'] or x['openings'] or x.get('prints') or x.get('recaps'))      # nothing for the page to show

def list_shared():
    """data/viewers.json: how many episodes of each show viewers sent the times of, with an account or without. The page can't list a folder."""
    shows = collections.defaultdict(set)
    for path in glob.glob(os.path.join(DATA, 'shared', '*.json')) + glob.glob(os.path.join(DATA, 'anonymous', '*.json')):
        if only_without(x := load(path)): continue
        shows[os.path.basename(path)[:-5]] |= {(f['season'], f['episode']) for f in x['files']}
    write(os.path.join(DATA, 'viewers.json'), {show: len(of) for show, of in sorted(shows.items())})

def list_titles():
    """data/titles.json: the names of what only viewers told, so that the page can show and find it, and how much of it there is."""
    files = {r['show']: [] for r in load(REFUSED, []) + load(MARKED, [])}
    for path in sorted(glob.glob(os.path.join(DATA, 'shared', '*.json')) + glob.glob(os.path.join(DATA, 'anonymous', '*.json'))):
        if not only_without(load(path)): files.setdefault(os.path.basename(path)[:-5], []).append(path)
    known_here = {f"mal-{a['mal']}" for a in load(INDEX, [])}; old = load(TITLES, {}); now = {}
    for show, of in files.items():
        if show in known_here: continue
        told = [load(path) for path in of]; episodes = [f for t in told for f in t['files']]
        # Episodes, however many releases of them there are, and the openings Nuvio knows by their sound.
        much = {kind + 's': len({(f['season'], f['episode']) for f in episodes if f.get(kind)}) for kind in ('opening', 'ending')}
        if credits := sum('credits' in f for f in episodes): much['credits'] = credits
        if recaps := len({(f['season'], f['episode']) for f in episodes if f.get('recap')}): much['recaps'] = recaps
        much['learned'] = sum(len(t.get('prints', t.get('openings', []))) for t in told)
        if show in old: now[show] = {**old[show], **much}; continue
        # What AnimeThemes doesn't have goes by the numbers viewers sent with it.
        numbers = {k: v for t in told for k, v in t.get('ids', {}).items()}
        imdb = show if show.startswith('tt') else numbers.get('imdb')
        if not imdb: continue
        try: found = cinemeta(imdb)
        except (OSError, ValueError, AttributeError) as e: print('no name for', show, type(e).__name__); continue      # the next run asks again
        if found: now[show] = {**found, **much, **{k: int(numbers[k]) for k in ('anilist', 'kitsu') if k in numbers and show.startswith('mal-')}}
    if now != old: write(TITLES, now)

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

def inbox(after):
    """What came to Cloudflare: [(voice, contribution)], the voices it no longer believes, and the last number."""
    place, key = os.environ.get('OPENINGS_INBOX'), os.environ.get('OPENINGS_READ_KEY')
    if not place or not key: return [], [], after
    found, last, removed = [], after, []
    while len(found) < MOST_ISSUES:
        # Up to `after` it is saved here; what comes now isn't yet.
        question = urllib.request.Request(f'{place}/v1/contributions?after={last}&taken={after}', headers={'Authorization': 'Bearer ' + key, 'User-Agent': 'nuvio-openings/2'})
        with urllib.request.urlopen(question, timeout=30) as r: some = json.load(r, parse_constant=lambda name: None)
        found += [(x['voice'], x['n'], x['body']) for x in some['new']]; removed = some['removed']
        if some['new']: last = some['new'][-1]['n']
        if not some['more']: break
    good = []
    for voice, n, body in found:
        try: good.append((voice, checked(body)))
        except ValueError as e: print('refused', n, 'of the inbox:', e)
    return good, removed, last

def main():
    if '--folder' in sys.argv:
        new, last = [], None
        for n, path in enumerate(sorted(glob.glob(os.path.join(sys.argv[sys.argv.index('--folder') + 1], '*.json')))):
            x = load(path); new.append((n, x['user'], x['title'], x['body']))
    else:
        last = load(LAST, {'issue': 0}); new = issues(last['issue'])
    good = []
    for n, user, title, body in new:
        if not TITLE.fullmatch(title or ''): continue      # somebody wrote to us
        try: good.append((user, read(body)))
        except ValueError as e: print('refused', n, e if type(e) is ValueError else 'not JSON')
    added = take(good); keep_refused(good, False, ())
    if last is not None:
        now = {**last, 'issue': new[-1][0]} if new else dict(last)
        # Without Cloudflare everything else goes on; it keeps what waits there.
        try: sent, removed, now['anonymous'] = inbox(last.get('anonymous', 0))
        except (OSError, ValueError, KeyError, TypeError) as e: print('the inbox does not answer:', type(e).__name__, e)
        else: take(sent, True, removed); keep_refused(sent, True, removed); print(f'{len(sent)} taken from the inbox')
        if now != last and (new or now.get('anonymous')): write(LAST, now)
    list_shared(); list_refused(); list_marked(); list_titles()
    print(f'{len(new)} new issues, {len(good)} taken, {added} new fingerprints of themes')

if __name__ == '__main__': main()
