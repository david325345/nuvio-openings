"""What a certain kind of device sent, and when it was taken:  python3 tools/sent-from.py android|tvos|unsaid|all [--list] [--since 2027-01-01]
Counts it by shows, files, times and fingerprints, and what viewers said themselves: times set by hand, times that don't fit
and seasons or episodes without an opening. With --list also all of it, one a line, the newest first, in this computer's time.
It is when the database took it; when it was sent isn't known. What sent it is known since January 2027, and only where it said
so: `unsaid` is the rest, nearly all of it Nuvio for Apple TV. It needs the whole folders votes and data/shared and data/anonymous."""
import collections, datetime, glob, os, sys
from anime_file import DATA, INDEX, ROOT, load
from prints import as_sent

KINDS = ('opening', 'ending', 'recap', 'credits')

def is_from(platform, sent): return platform == 'all' or (sent or 'unsaid') == platform

def sent_from(platform):
    """(the way it was shared, show, file with what one voice said of it), (way, show, fingerprint) and (way, show, season, episode, a recap's fingerprint)."""
    files, sounds, recaps = [], [], []
    for way, folder in (('shared', os.path.join(ROOT, 'votes')), ('anonymous', os.path.join(ROOT, 'votes', 'anonymous'))):
        for path in sorted(glob.glob(os.path.join(folder, '*.json'))):
            show = os.path.basename(path)[:-5]
            if not show.startswith(('tt', 'mal-')): continue
            said = load(path, []); said = said['files'] if isinstance(said, dict) else said
            for f in said:
                for v in sorted({v for kind in KINDS for v in f.get(kind, {})} | {v for by in f.get('byHand', {}).values() for v in by}):
                    if not is_from(platform, sent := f.get('from', {}).get(v)): continue
                    told = {kind: [f[kind][v]] for kind in KINDS if f.get(kind, {}).get(v)}
                    by_hand = {kind: [by[v]['parts']] for kind, by in f.get('byHand', {}).items() if by.get(v, {}).get('parts')}
                    files.append((way, show, {**{k: f.get(k) for k in ('season', 'episode', 'duration', 'size')}, **told, **({'byHand': by_hand} if by_hand else {}), 'from': sent or 'unsaid', 'when': f.get('when', {}).get(v)}))
    for way in ('shared', 'anonymous'):
        for path in sorted(glob.glob(os.path.join(DATA, way, '*.json'))):
            sounds += [(way, os.path.basename(path)[:-5], o) for o in as_sent(load(path), 'openings') if is_from(platform, o.get('from'))]
        for path in sorted(glob.glob(os.path.join(DATA, 'recaps', way, '*.json'))):
            show, season, episode = os.path.basename(path)[:-5].rsplit('-', 2)
            recaps += [(way, show, int(season), int(episode), s) for s in as_sent(load(path), 'sounds') if is_from(platform, s.get('from'))]
    return files, sounds, recaps

def said_from(platform):
    """What its viewers said doesn't fit, and (show, "2" or "2:7", what sent it, when) where they said no opening is."""
    of = lambda name, nothing: [load(os.path.join(ROOT, 'votes', f'{name}{way}.json'), nothing) for way in ('', '-anonymous')]
    return [r for all in of('refused', []) for r in all if is_from(platform, r.get('from'))], [
        (show, where, v.get('from') or 'unsaid', v.get('when')) for all in of('without', {}) for show, places in all.items() for where, by in places.items() for v in by.values() if is_from(platform, v.get('from'))]

def lines(platform):
    """(when it was taken or nothing, what sent it, show, what it is) of everything, the newest first."""
    files, sounds, recaps = sent_from(platform); refused, without = said_from(platform); found = []
    at = lambda season, episode: f'S{season:02}E{episode:02}'
    for way, show, f in files:
        times = [f"{kind} {t['start']:.0f}-{t['end']:.0f}" for kind in ('opening', 'ending', 'recap') for t in f.get(kind, [])]
        times += [f"credits {c['parts'][0]['start']:.0f}-{c['parts'][-1]['end']:.0f}" if c.get('parts') else 'no credits' for c in f.get('credits', [])]
        times += [f"{kind} by hand {parts[0]['start']:.0f}-{parts[-1]['end']:.0f}" for kind, of in f.get('byHand', {}).items() for parts in of]
        found.append((f['when'], f['from'], show, f"{at(f['season'], f['episode'])}  {'  '.join(times) or 'what was there does not fit'}"))
    for way, show, o in sounds: found.append((o.get('when'), o.get('from') or 'unsaid', show, f"{at(o['season'], o['sound']['episode'])}  fingerprint of the opening"))
    for way, show, season, episode, s in recaps: found.append((s.get('when'), s.get('from') or 'unsaid', show, f'{at(season, episode)}  fingerprint of the recap'))
    for r in refused: found.append((r.get('when'), r.get('from') or 'unsaid', r['show'], f"{at(r['season'], r['episode'])}  doesn't fit: {r['kind']} {r['start']:.0f}-{r['end']:.0f} told by {r['source']}"))
    for show, where, sent, when in without: found.append((when, sent, show, f"{at(*map(int, where.split(':'))) if ':' in where else f'S{int(where):02}'}  has no opening"))
    return sorted(found, key=lambda x: (x[0] or '', x[2], x[3]), reverse=True)

def here(when):
    """The same minute on this computer's clock."""
    return datetime.datetime.strptime(when, '%Y-%m-%dT%H:%MZ').replace(tzinfo=datetime.timezone.utc).astimezone().strftime('%Y-%m-%d %H:%M') if when else '?' * 16

def main():
    known = ('android', 'tvos', 'unsaid', 'all')
    if len(sys.argv) < 2 or sys.argv[1] not in known: sys.exit(__doc__)
    files, sounds, recaps = sent_from(sys.argv[1]); much = collections.Counter(kind for _, _, f in files for kind in KINDS for _ in f.get(kind, []))
    different = len({(way, show, f['season'], f['episode'], f['duration'], f['size']) for way, show, f in files})
    print(f'{sys.argv[1]}: {len({x[1] for x in files + sounds + recaps})} shows, {different} files,', ', '.join(f'{n} {kind} times' for kind, n in much.items()) or 'no times', f'and {len(sounds) + len(recaps)} fingerprints')
    refused, without = said_from(sys.argv[1]); print(f"Told by viewers: {sum(len(of) for _, _, f in files for of in f.get('byHand', {}).values())} set by hand, {len(refused)} that don't fit, {len(without)} without an opening")
    if '--list' not in sys.argv: return
    since = sys.argv[sys.argv.index('--since') + 1] if '--since' in sys.argv[:-1] else ''
    titles = {**{f"mal-{a['mal']}": a.get('title') or a.get('name') for a in load(INDEX, [])}, **{k: v.get('title') or v.get('name') for k, v in load(os.path.join(DATA, 'titles.json'), {}).items()}}
    for when, sent, show, what in lines(sys.argv[1]):
        if here(when) >= since: print(f"{here(when)}  {sent:8} {titles.get(show) or show}  {what}")

if __name__ == '__main__': main()
