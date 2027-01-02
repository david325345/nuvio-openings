"""The two formats of fingerprints here, both by the loudest places of a sound: the time of each and its pitch.

shazam       ShazamKit's signatures, as the open source project SongRec describes them: what Nuvio for Apple TV made first.
themeprint   those of Themeprint, Nuvio's own program for it (themeprint.h there), about 10 KB a minute.

What viewers sent is kept in the format it came in: the first under `openings` (`sounds` of a recap), marked as being for
ShazamKit, for those who can read nothing else. Under `prints` are the second ones, and the first ones written over
(`madeFrom`): the same points, only in the second format, so that one program reads them all."""
import base64, struct

SHAZAM, THEMEPRINT = 'shazam', 'themeprint'
FRONT, HEAD, LATE, LOWEST, QUARTERS, LONGEST = 12, 48, 7, 32 * 64, 672 * 4, 1 << 24
PAUSE, LONGEST_GAP = 0xffff, 15

def format_of(signature):
    try: start = base64.b64decode(signature[:16], validate=True)
    except (ValueError, TypeError): return None
    return SHAZAM if start[:4] == b'\x80\x25\x80\x25' else THEMEPRINT if start[:4] == b'TPR\x01' else None

def points_of(file):
    """[(step of 8 ms, quarter of 7.8125 Hz above 250 Hz)] in a file of ShazamKit's format. None when it isn't one."""
    word = lambda at: struct.unpack_from('<I', file, at)[0]
    if len(file) < FRONT + HEAD + 8 or word(0) != 0x25802580 or word(FRONT) != 0xcafe2580: return None
    points, at = [], FRONT + HEAD + 8
    while at + 8 <= len(file):
        length = word(at + 4); end = at + 8 + length
        if end > len(file): return None
        at, time = at + 8, 0
        while at + 5 <= end:
            if file[at] == 255: time = word(at + 1)
            else:
                time += file[at]
                if time > LONGEST: return None
                # Pitches are in 64ths of a bin there.
                pitch = (struct.unpack_from('<H', file, at + 3)[0] - LOWEST + 8) >> 4
                if 0 <= pitch < QUARTERS and time >= LATE: points.append((time - LATE, pitch))
            at += 5
        at = end + -length % 4
    return sorted(points) or None

def written(points):
    words, before = [], 0
    for time, pitch in points:
        while time - before >= LONGEST_GAP: words.append(PAUSE); before += LONGEST_GAP
        words.append(time - before << 12 | pitch); before = time
    return b'TPR\x01' + struct.pack('<I', len(words)) + struct.pack(f'<{len(words)}H', *words)

def own(signature):
    """One of ShazamKit's as Themeprint writes it, or None."""
    try: points = points_of(base64.b64decode(signature))
    except (ValueError, struct.error): return None
    return base64.b64encode(written(points)).decode() if points else None

def format_of_sound(sound):
    """Of all its pieces. None when they differ: nobody could compare it whole."""
    kinds = {format_of(p.get('signature')) for p in sound['pieces']}
    return kinds.pop() if len(kinds) == 1 else None

def own_sound(sound):
    pieces = [{**p, 'signature': own(p['signature'])} for p in sound['pieces']]
    return {**sound, 'pieces': pieces} if all(p['signature'] for p in pieces) else None

def as_sent(record, first):
    """All of a file as it came: ShazamKit's from `first`, Themeprint's from `prints`, without those written over."""
    plain = lambda x: {k: v for k, v in x.items() if k != 'for'}
    return [plain(x) for x in record.get(first, [])] + [x for x in record.get('prints', []) if 'madeFrom' not in x]

def for_file(heard, first, most, same):
    """{first: ShazamKit's, 'prints': Themeprint's and then those written over, up to `most` of the `same` kind}."""
    theirs = [x for x in heard if format_of_sound(x['sound']) == SHAZAM]; prints = [x for x in heard if format_of_sound(x['sound']) == THEMEPRINT]
    for x in theirs:
        alike = [p for p in prints if same(p) == same(x)]
        if len(alike) >= most or any(p['sound']['episode'] == x['sound']['episode'] and p['sound']['opening'] == x['sound']['opening'] and 'madeFrom' not in p for p in alike): continue
        if sound := own_sound(x['sound']): prints.append({**x, 'madeFrom': SHAZAM, 'sound': sound})
    return {first: [{**x, 'for': SHAZAM} for x in theirs], **({'prints': prints} if prints else {})}

def main():
    """Writes over all that viewers sent before: python3 tools/prints.py. Another time it changes nothing."""
    import glob, os
    from anime_file import DATA, load, write
    changed = count = 0
    for first, most, same, places in (('openings', 4, lambda o: (o['season'], o.get('language')), ('shared', 'anonymous')), ('sounds', 2, lambda s: s.get('language'), ('recaps/shared', 'recaps/anonymous'))):
        for path in sorted(p for place in places for p in glob.glob(os.path.join(DATA, place, '*.json'))):
            old = load(path); new = {k: v for k, v in old.items() if k != 'prints'}; new.update(for_file(as_sent(old, first), first, most, same))
            count += len(new.get('prints', []))
            if new != old: write(path, new); changed += 1
    print(changed, 'files changed,', count, 'sounds in the format of Themeprint')

if __name__ == '__main__': main()
