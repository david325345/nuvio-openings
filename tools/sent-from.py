"""What a certain kind of device sent:  python3 tools/sent-from.py android [--list]
Counts it by shows, files, times and fingerprints, and what viewers said themselves: times set by hand, times that don't fit
and seasons or episodes without an opening. With --list also all of it, one a line. What sent them is known since January
2027, and only where it said so."""
import collections, glob, os, sys
from anime_file import DATA, INDEX, ROOT, load

def sent_from(platform):
    """(the way it was shared, show, file with only that platform's voices) and (way, show, fingerprint)."""
    files, sounds = [], []
    for way, folder in (('shared', os.path.join(ROOT, 'votes')), ('anonymous', os.path.join(ROOT, 'votes', 'anonymous'))):
        for path in sorted(glob.glob(os.path.join(folder, '*.json'))):
            show = os.path.basename(path)[:-5]
            if not show.startswith(('tt', 'mal-')): continue
            said = load(path, []); said = said['files'] if isinstance(said, dict) else said
            for f in said:
                voices = {v for v, p in f.get('from', {}).items() if p == platform}
                told = {kind: [t for v, t in f.get(kind, {}).items() if v in voices and t] for kind in ('opening', 'ending', 'recap', 'credits')}
                by_hand = {kind: [m['parts'] for v, m in by.items() if v in voices and m.get('parts')] for kind, by in f.get('byHand', {}).items()}
                if voices: files.append((way, show, {**{k: f.get(k) for k in ('season', 'episode', 'duration', 'size')}, **{k: of for k, of in told.items() if of}, **({'byHand': by_hand} if any(by_hand.values()) else {})}))
    for way in ('shared', 'anonymous'):
        for path in sorted(glob.glob(os.path.join(DATA, way, '*.json'))):
            sounds += [(way, os.path.basename(path)[:-5], o) for o in load(path).get('openings', []) if o.get('from') == platform]
    return files, sounds

def said_from(platform):
    """What its viewers said doesn't fit, and (show, "2" or "2:7") where they said no opening is."""
    of = lambda name, nothing: [load(os.path.join(ROOT, 'votes', f'{name}{way}.json'), nothing) for way in ('', '-anonymous')]
    return [r for all in of('refused', []) for r in all if r.get('from') == platform], [
        (show, where) for all in of('without', {}) for show, places in all.items() for where, by in places.items() if isinstance(by, dict) and platform in by.values()]

def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    files, sounds = sent_from(sys.argv[1]); much = collections.Counter(kind for _, _, f in files for kind in ('opening', 'ending', 'recap', 'credits') for _ in f.get(kind, []))
    print(f'{sys.argv[1]}: {len({s for _, s, _ in files + sounds})} shows, {len(files)} files,', ', '.join(f'{n} {kind} times' for kind, n in much.items()) or 'no times', f'and {len(sounds)} fingerprints')
    refused, without = said_from(sys.argv[1]); print(f"Told by viewers: {sum(len(of) for _, _, f in files for of in f.get('byHand', {}).values())} set by hand, {len(refused)} that don't fit, {len(without)} without an opening")
    if '--list' not in sys.argv: return
    titles = {**{f"mal-{a['mal']}": a.get('title') or a.get('name') for a in load(INDEX, [])}, **{k: v.get('title') or v.get('name') for k, v in load(os.path.join(DATA, 'titles.json'), {}).items()}}
    heard = {(way, show, o['season'], o['sound']['episode']) for way, show, o in sounds}
    for way, show, f in files:
        times = '  '.join(f"{kind} {t['start']:.0f}-{t['end']:.0f}" for kind in ('opening', 'ending', 'recap') for t in f.get(kind, []))
        times += ''.join(f"  {kind} by hand {parts[0]['start']:.0f}-{parts[-1]['end']:.0f}" for kind, of in f.get('byHand', {}).items() for parts in of)
        print(f"{way:9} {show:12} S{f['season']:02}E{f['episode']:02}  {times}{'  + fingerprint' if (way, show, f['season'], f['episode']) in heard else ''}  {titles.get(show) or ''}".rstrip())
    for r in refused: print(f"doesn't fit {r['show']:12} S{r['season']:02}E{r['episode']:02}  {r['kind']} {r['start']:.0f}-{r['end']:.0f} told by {r['source']}  {titles.get(r['show']) or ''}".rstrip())
    for show, where in without: print(f"no opening  {show:12} {where}  {titles.get(show) or ''}".rstrip())

if __name__ == '__main__': main()
