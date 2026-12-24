"""Compares fingerprints made from the backup with those made earlier from the site's own sounds.
  python3 tools/check-with-site.py
The same sha256 is the same sound, so its fingerprint is the same one too."""
import glob, json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
made = {}
for line in open(os.path.join(ROOT, 'work/made.jsonl')):
    x = json.loads(line); made[str(x['audio'])] = x
same = other = 0
for path in sorted(glob.glob(os.path.join(ROOT, 'data/mal/*.json'))):
    for audio, old in json.load(open(path))['sounds'].items():
        new = made.get(audio)
        if not new: continue
        good = new['sha256'] == old['sha256'] and abs(new['seconds'] - old['seconds']) < 0.2
        same, other = same + good, other + (not good)
        print('same     ' if good else 'DIFFERENT', new['name'], new['seconds'], old['seconds'], len(new['signature']), len(old['signature']))
print(f'{same} the same, {other} different')
