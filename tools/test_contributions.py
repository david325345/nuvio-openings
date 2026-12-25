"""What viewers send, from both ways to the files Nuvio reads:  python3 tools/test_contributions.py
GitHub and Cloudflare are stood in for by a small server here; nothing leaves this Mac."""
import base64, http.server, importlib.util, json, os, sys, tempfile, threading, unittest, urllib.parse
TOOLS = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, TOOLS)
state = {}

class Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
        if self.path.startswith('/meta/'):
            state['asked'].append(self.path); name = state['names'].get(self.path)
            if not name: self.send_response(503 if state['down'] else 404); self.end_headers(); return
            thing = {'meta': name}
        elif '/issues' in self.path: thing = [i for i in reversed(state['issues'])] if q['page'] == '1' else []
        elif state['down'] or self.headers['Authorization'] != 'Bearer read': self.send_response(503); self.end_headers(); return
        else:
            state['taken'] = int(q['taken'])
            new = [x for x in state['inbox'] if x['n'] > int(q['after'])]; thing = {'new': new[:2], 'more': len(new) > 1, 'removed': state['removed']}
        data = json.dumps(thing).encode(); self.send_response(200); self.end_headers(); self.wfile.write(data)
    def log_message(self, *a): pass

def finding(episode=1, opening=(90, 180), **more):
    return {'format': 1, 'show': 'mal-52991', 'season': 1, 'episode': episode, 'duration': 1440, 'size': 500_000_000, 'opening': {'start': opening[0], 'end': opening[1]}, 'ids': {'imdb': 'tt22248376'}, **more}
def learned(episode): return {'episode': episode, 'opening': {'start': 90, 'end': 180}, 'pieces': [{'start': 88, 'duration': 100, 'signature': base64.b64encode(b'x' * 200).decode()}]}

class Contributions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Server); threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.at = f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls): cls.server.shutdown(); cls.server.server_close()
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(); state.update(issues=[], inbox=[], removed=[], down=False, taken=None, asked=[], names={})
        os.environ.update(OPENINGS_ROOT=self.folder.name, GITHUB_API_URL=self.at, GITHUB_REPOSITORY='test/openings', GITHUB_TOKEN='x', OPENINGS_INBOX=self.at, OPENINGS_READ_KEY='read', CINEMETA=self.at)
        for name in ('anime_file', 'take'): sys.modules.pop(name, None)
        spec = importlib.util.spec_from_file_location('take', os.path.join(TOOLS, 'take-contributions.py')); self.take = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.take); sys.argv = ['take']
    def tearDown(self): self.folder.cleanup()
    def account(self, user, x):
        state['issues'].append({'number': len(state['issues']) + 1, 'user': {'id': user}, 'title': f"Opening: {x['show']} S01E{x['episode']:02}", 'body': '```json\n' + json.dumps(x) + '\n```'})
    def nobody(self, voice, x): state['inbox'].append({'n': len(state['inbox']) + 1, 'voice': voice, 'body': x})
    def file(self, *path):
        path = os.path.join(self.folder.name, *path)
        if os.path.exists(path):
            with open(path) as f: return json.load(f)
    def times(self, kind): return [(f['episode'], f.get('opening', {}).get('start')) for f in (self.file('data', kind, 'mal-52991.json') or {'files': []})['files']]

    def test_both_ways_are_kept_apart(self):
        self.account(7, finding()); self.nobody('aa', finding(opening=(300, 390))); self.nobody('bb', finding(2)); self.nobody('cc', finding(3))
        self.take.main()
        self.assertEqual(self.times('shared'), [(1, 90)]); self.assertEqual(self.times('anonymous'), [(1, 300), (2, 90), (3, 90)])
        self.assertEqual(self.file('votes', 'last.json'), {'issue': 1, 'anonymous': 3}); self.assertEqual(state['taken'], 0)
        self.assertEqual(self.file('data', 'viewers.json'), {'mal-52991': 3})
        self.assertEqual([e['episodes'] for e in self.file('data', 'news.json')['viewers']], [[1, 2, 3]] if len(self.file('data', 'news.json')['viewers']) == 1 else None)
        self.assertNotIn('aa', json.dumps(self.file('data', 'anonymous', 'mal-52991.json')))
        before = self.file('data', 'shared', 'mal-52991.json')
        self.take.main(); self.assertEqual(state['taken'], 3, 'only what is saved may be thrown away there')
        self.assertEqual(self.file('data', 'shared', 'mal-52991.json'), before); self.assertEqual(self.times('anonymous'), [(1, 300), (2, 90), (3, 90)])

    def test_one_without_an_account_cannot_silence_an_account(self):
        self.account(7, finding()); self.take.main()
        self.nobody('aa', finding(opening=None and 0 or (0, 1), wrong=['opening'])); self.nobody('bb', finding(opening=(300, 390))); self.nobody('cc', finding(opening=(300, 390)))
        self.take.main(); self.assertEqual(self.times('shared'), [(1, 90)]); self.assertEqual(self.times('anonymous'), [(1, 300)])

    def test_two_disagree_and_the_third_decides(self):
        self.nobody('aa', finding()); self.nobody('bb', finding(opening=(300, 390))); self.take.main(); self.assertIsNone(self.file('data', 'anonymous', 'mal-52991.json'))
        self.nobody('cc', finding()); self.take.main(); self.assertEqual(self.times('anonymous'), [(1, 90)])

    def test_a_blocked_sender_takes_nothing_of_the_others_along(self):
        self.nobody('aa', finding(opening=(300, 390), learned=learned(1), nameHash='a' * 64)); self.nobody('bb', finding(nameHash='b' * 64)); self.nobody('cc', finding(2, learned=learned(2)))
        self.take.main(); self.assertEqual(self.times('anonymous'), [(2, 90)]); self.assertEqual(len(self.file('data', 'anonymous', 'mal-52991.json')['openings']), 2)
        state['removed'] = ['aa']; self.take.main()
        x = self.file('data', 'anonymous', 'mal-52991.json')
        self.assertEqual(self.times('anonymous'), [(1, 90), (2, 90)]); self.assertEqual([o['sound']['episode'] for o in x['openings']], [2]); self.assertEqual(x['files'][0]['names'], ['b' * 64])
        self.assertNotIn('aa', json.dumps(self.file('votes', 'anonymous', 'mal-52991.json')).replace('a' * 64, '')); self.assertNotIn('by', x['openings'][0])
        state['removed'] = ['aa', 'bb', 'cc']; self.take.main()
        self.assertIsNone(self.file('data', 'anonymous', 'mal-52991.json')); self.assertIsNone(self.file('votes', 'anonymous', 'mal-52991.json')); self.assertEqual(self.file('data', 'viewers.json'), {})

    def test_sounds_of_AnimeThemes_come_only_from_accounts(self):
        self.nobody('aa', finding(themes=[{'link': 'https://a.animethemes.moe/X-OP1.ogg', 'seconds': 90, 'signature': base64.b64encode(b'x' * 200).decode()}])); self.take.main()
        self.assertFalse(os.path.exists(os.path.join(self.folder.name, 'data', 'mal')))

    def test_without_Cloudflare_the_rest_goes_on(self):
        self.account(7, finding()); self.nobody('aa', finding(2)); state['down'] = True; self.take.main()
        self.assertEqual(self.times('shared'), [(1, 90)]); self.assertEqual(self.file('votes', 'last.json'), {'issue': 1})
        state['down'] = False; self.take.main(); self.assertEqual(self.times('anonymous'), [(2, 90)])
        del os.environ['OPENINGS_INBOX']; self.take.main(); self.assertEqual(self.file('votes', 'last.json')['anonymous'], 1)

    def test_nonsense_is_left_out(self):
        for x in (None, 5, [], {}, {'format': 1, 'show': '../../x'}, finding(1, (900, 100)), finding(1, (0, 1000)), {**finding(), 'duration': 'long'}): self.nobody('aa', x)
        self.nobody('bb', finding(4)); self.take.main(); self.assertEqual(self.times('anonymous'), [(4, 90)]); self.assertEqual(self.file('votes', 'last.json')['anonymous'], 9)

    def test_shows_outside_anime_get_a_name(self):
        state['names'] = {'/meta/series/tt0944947.json': {'name': ' A series ', 'releaseInfo': '2011-2019'}, '/meta/movie/tt0083658.json': {'name': 'A film', 'year': '1982'}, '/meta/series/tt5555555.json': {'name': 'Rare anime'}}
        self.nobody('aa', {**finding(2), 'show': 'tt0944947', 'ids': {}}); self.account(1, {**finding(), 'show': 'tt0083658', 'ids': {}})
        self.account(1, {**finding(), 'show': 'mal-777', 'ids': {'imdb': 'tt5555555', 'anilist': '888'}}); self.nobody('aa', {**finding(), 'show': 'tt7777777'})
        self.take.main(); names = self.file('data', 'titles.json')
        self.assertEqual(names['tt0944947'], {'title': 'A series', 'kind': 'series', 'imdb': 'tt0944947', 'year': 2011, 'openings': 1, 'endings': 0, 'learned': 0})
        self.assertEqual(names['tt0083658'], {'title': 'A film', 'kind': 'film', 'imdb': 'tt0083658', 'year': 1982, 'openings': 1, 'endings': 0, 'learned': 0})
        self.assertEqual(names['mal-777'], {'title': 'Rare anime', 'kind': 'series', 'imdb': 'tt5555555', 'anilist': 888, 'openings': 1, 'endings': 0, 'learned': 0})
        self.assertNotIn('tt7777777', names)
        # The numbers go on with what comes later: another episode, and another release of the same one.
        self.nobody('aa', {**finding(3), 'show': 'tt0944947', 'ids': {}}); self.take.main(); self.assertEqual(self.file('data', 'titles.json')['tt0944947']['openings'], 2)
        self.nobody('aa', {**finding(2), 'show': 'tt0944947', 'ids': {}}); self.take.main(); names = self.file('data', 'titles.json'); self.assertEqual(names['tt0944947']['openings'], 2)
        # Those with a name are not asked for again, and one that is gone leaves the list.
        state['asked'].clear(); state['down'] = True; self.take.main(); self.assertEqual(state['asked'], ['/meta/series/tt7777777.json']); self.assertEqual(self.file('data', 'titles.json'), names)
        state['down'] = False; state['removed'] = ['aa']; self.take.main(); self.assertEqual(sorted(self.file('data', 'titles.json')), ['mal-777', 'tt0083658'])

if __name__ == '__main__': unittest.main()
