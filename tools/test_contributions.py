"""What viewers send, from both ways to the files Nuvio reads:  python3 tools/test_contributions.py
GitHub and Cloudflare are stood in for by a small server here; nothing leaves this Mac."""
import base64, datetime, http.server, importlib.util, json, os, struct, sys, tempfile, threading, unittest, urllib.parse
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
    def do_POST(self):      # AniList
        ids = json.loads(self.rfile.read(int(self.headers['Content-Length'])))['variables']['ids']; state['asked'].append(ids)
        if state['down']: self.send_response(503); self.end_headers(); return
        self.send_response(200); self.end_headers(); self.wfile.write(json.dumps({'data': {'Page': {'media': [{'id': i, 'startDate': state['names'][i]} for i in ids if i in state['names']]}}}).encode())
    def log_message(self, *a): pass

def finding(episode=1, opening=(90, 180), **more):
    return {'format': 1, 'show': 'mal-52991', 'season': 1, 'episode': episode, 'duration': 1440, 'size': 500_000_000, 'opening': {'start': opening[0], 'end': opening[1]}, 'ids': {'imdb': 'tt22248376'}, **more}

def shazam(letter=b'x'):
    """A file of ShazamKit's format with 40 points, different for each letter."""
    points = b''.join(bytes((10, 0, 0)) + struct.pack('<H', 32 * 64 + 16 * (letter[0] + n)) for n in range(40))
    return base64.b64encode(struct.pack('<3I', 0x25802580, 0, 0) + struct.pack('<I', 0xcafe2580) + bytes(44) + bytes(8) + struct.pack('<2I', 0x60030040, len(points)) + points + bytes(-len(points) % 4)).decode()
def own(letter=b'x'): return base64.b64encode(b'TPR\x01' + struct.pack('<I', 60) + struct.pack('<60H', *(3 << 12 | letter[0] + n for n in range(60)))).decode()
def learned(episode, signature=shazam()): return {'episode': episode, 'opening': {'start': 90, 'end': 180}, 'pieces': [{'start': 88, 'duration': 100, 'signature': signature}]}

class Contributions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Server); threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.at = f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls): cls.server.shutdown(); cls.server.server_close()
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(); state.update(issues=[], inbox=[], removed=[], down=False, taken=None, asked=[], names={})
        os.environ.update(OPENINGS_ROOT=self.folder.name, GITHUB_API_URL=self.at, GITHUB_REPOSITORY='test/openings', GITHUB_TOKEN='x', OPENINGS_INBOX=self.at, OPENINGS_READ_KEY='read', CINEMETA=self.at, ANILIST_API=self.at)
        for name in ('anime_file', 'take', 'days', 'prints'): sys.modules.pop(name, None)
        spec = importlib.util.spec_from_file_location('take', os.path.join(TOOLS, 'take-contributions.py')); self.take = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.take); self.take.clock = lambda: '2027-01-02T10:00Z'; sys.argv = ['take']
    def tearDown(self): self.folder.cleanup()
    def account(self, user, x):
        state['issues'].append({'number': len(state['issues']) + 1, 'user': {'id': user}, 'title': f"Opening: {x['show']} S01E{x['episode']:02}", 'body': '```json\n' + json.dumps(x) + '\n```'})
    def nobody(self, voice, x): state['inbox'].append({'n': len(state['inbox']) + 1, 'voice': voice, 'body': x})
    def file(self, *path):
        path = os.path.join(self.folder.name, *path)
        if os.path.exists(path):
            with open(path) as f: return json.load(f)
    def times(self, kind): return [(f['episode'], f.get('opening', {}).get('start')) for f in (self.file('data', kind, 'mal-52991.json') or {'files': []})['files']]

    def test_who_looked_before_a_chapter_knows_the_ending_best(self):
        late = {'start': 1310, 'end': 1400, 'source': 'chapters'}; first = {**late, 'start': 1301}
        ending = lambda: [(f.get('ending', {}).get('start'), f.get('endingSeen')) for f in self.file('data', 'anonymous', 'mal-52991.json')['files']]
        self.nobody('aa', finding(ending=late)); self.nobody('bb', finding(ending=late)); self.take.main()
        self.assertEqual(ending(), [(1310, None)])
        self.nobody('cc', finding(ending=first, endingSeen=True)); self.take.main()
        self.assertEqual(ending(), [(1301, True)])
        self.assertEqual(self.file('data', 'anonymous', 'mal-52991.json')['files'][0]['ending'], {'start': 1301, 'end': 1400})
        # Heard in the sound, or only said: that isn't looking before a chapter.
        self.nobody('dd', finding(2, ending={**first, 'source': 'sound'}, endingSeen=True)); self.nobody('dd', finding(3, ending=first, endingSeen='yes')); self.nobody('dd', finding(4, endingSeen=True)); self.take.main()
        self.assertEqual(ending(), [(1301, True), (1301, None), (1301, None), (None, None)])
        # It can still not fit.
        self.nobody('ee', finding(wrong=['ending'])); self.take.main()
        self.assertEqual(ending()[0], (None, None))

    def test_the_size_of_a_whole_pack_is_nobodys(self):
        tracks = {'audio': ['jpn'], 'subtitles': ['eng']}
        self.nobody('aa', finding(1, size=91_109_908_552, tracks=tracks)); self.nobody('bb', finding(1, size=91_109_908_552, tracks=tracks))
        self.nobody('cc', finding(2, size=5_602_412_857)); self.nobody('dd', finding(3, size=5_602_412_857, duration=1452)); self.nobody('ee', finding(4))
        self.take.main(); self.take.main(); self.take.main()
        files = self.file('data', 'anonymous', 'mal-52991.json')['files']
        self.assertEqual([(f['episode'], f.get('size')) for f in files], [(1, None), (2, None), (3, None), (4, 500_000_000)])
        self.assertEqual(len(self.file('votes', 'anonymous', 'mal-52991.json')['files'][0]['opening']), 2)

    def recap_sound(self, episode, start=5, end=65, letter=b'r', heard=60, made=shazam): return {'episode': episode, 'opening': {'start': start, 'end': end}, 'pieces': [{'start': start, 'duration': heard, 'signature': made(letter)}]}

    def test_where_a_recap_is_and_how_it_sounds(self):
        recap = {'start': 5, 'end': 65, 'source': 'chapters'}
        self.account(7, finding(2, recap=recap, recapSound=self.recap_sound(2), audioLanguage='eng'))
        self.nobody('aa', finding(2, recap=recap, recapSound=self.recap_sound(2))); self.nobody('bb', finding(3, recap={'start': 900, 'end': 960}, recapSound=self.recap_sound(3, 900, 960)))
        self.nobody('cc', finding(4, recap={'start': 5, 'end': 400}, recapSound=self.recap_sound(4, heard=8)))
        self.take.main()
        for kind, language in (('shared', {'language': 'eng'}), ('anonymous', {})):
            show = self.file('data', kind, 'mal-52991.json')
            self.assertEqual([(f['episode'], f['recap']) for f in show['files'] if 'recap' in f], [(2, {'start': 5, 'end': 65})], 'none in the second half, none so long')
            self.assertEqual(show['recaps'], [{'season': 1, 'episode': 2, **language}]); self.assertEqual(show['openings'], [])
            told = self.file('data', 'recaps', kind, 'mal-52991-1-2.json'); self.assertEqual(told['sounds'], [{'sound': self.recap_sound(2), 'when': '2027-01-02T10:00Z', **language, 'for': 'shazam'}])
            self.assertEqual([(p['madeFrom'], p['sound']['opening'], p['sound']['pieces'][0]['signature'][:5]) for p in told['prints']], [('shazam', {'start': 5, 'end': 65}, 'VFBSA')])
        self.assertIsNone(self.file('data', 'recaps', 'anonymous', 'mal-52991-1-3.json')); self.assertIsNone(self.file('data', 'recaps', 'anonymous', 'mal-52991-1-4.json'))

    def test_a_recaps_sound_comes_on_its_own(self):
        """Nuvio sends it apart from the times: together they can be too long."""
        times, sound = finding(2, recap={'start': 5, 'end': 65}, audioLanguage='eng'), finding(2, recapSound=self.recap_sound(2), audioLanguage='eng'); del sound['opening']
        for x in (times, sound): self.account(7, x); self.nobody('aa', x)
        dub = {**sound, 'audioLanguage': 'jpn', 'recapSound': self.recap_sound(2, letter=b's')}; self.account(8, dub); self.take.main(); self.take.main()
        shared, anonymous = (self.file('data', kind, 'mal-52991.json') for kind in ('shared', 'anonymous'))
        self.assertEqual([len(x['files']) for x in (shared, anonymous)], [1, 1]); self.assertEqual(anonymous['recaps'], [{'season': 1, 'episode': 2, 'language': 'eng'}])
        self.assertEqual([r['language'] for r in shared['recaps']], ['eng', 'jpn']); self.assertEqual(len(self.file('data', 'recaps', 'shared', 'mal-52991-1-2.json')['sounds']), 2)

    def test_recaps_stay_and_go_with_their_voice(self):
        self.account(7, finding(2, recapSound=self.recap_sound(2))); self.nobody('aa', finding(2, recapSound=self.recap_sound(2))); self.nobody('bb', finding(2, recapSound=self.recap_sound(2, letter=b's')))
        self.take.main(); before = self.file('data', 'recaps', 'shared', 'mal-52991-1-2.json')
        self.account(8, finding(5)); self.nobody('cc', finding(2, recapSound=self.recap_sound(2, letter=b't'))); self.take.main()
        self.assertEqual(self.file('data', 'shared', 'mal-52991.json')['recaps'], [{'season': 1, 'episode': 2}]); self.assertEqual(self.file('data', 'recaps', 'shared', 'mal-52991-1-2.json'), before)
        self.assertEqual(len(self.file('data', 'recaps', 'anonymous', 'mal-52991-1-2.json')['sounds']), 2, 'two in one language are enough')
        state['removed'] = ['aa']; self.take.main()
        self.assertEqual([s['sound'] for s in self.file('data', 'recaps', 'anonymous', 'mal-52991-1-2.json')['sounds']], [self.recap_sound(2, letter=b's')])
        state['removed'] = ['aa', 'bb']; self.take.main()
        self.assertIsNone(self.file('data', 'recaps', 'anonymous', 'mal-52991-1-2.json')); self.assertNotIn('recaps', self.file('data', 'anonymous', 'mal-52991.json'))

    def test_a_recap_set_by_hand(self):
        show, sounds = lambda: self.file('data', 'anonymous', 'mal-52991.json'), lambda: self.file('data', 'recaps', 'anonymous', 'mal-52991-1-4.json')
        self.nobody('aa', finding(4, recap={'start': 5, 'end': 65})); self.nobody('bb', self.marked(4, opening={'recap': [(20, 80)]}))
        self.nobody('bb', finding(4, recapSound=self.recap_sound(4, 20, 80))); self.take.main(); [f] = show()['files']
        self.assertEqual((f['recap'], f['byHand']), ({'start': 20, 'end': 80}, {'recap': 1}), 'before what the chapters say'); self.assertEqual(self.file('data', 'marked.json')[0]['kind'], 'recap')
        self.assertEqual([s['sound']['opening'] for s in sounds()['sounds']], [{'start': 20, 'end': 80}])
        # Set again, the same sound has other times. Another viewer's stays.
        self.nobody('bb', self.marked(4, opening={'recap': [(24, 84)]})); self.nobody('bb', finding(4, recapSound=self.recap_sound(4, 24, 84))); self.nobody('cc', finding(4, recapSound=self.recap_sound(4, letter=b's')))
        self.take.main(); self.assertEqual(show()['files'][0]['recap'], {'start': 24, 'end': 84}); self.assertEqual([s['sound']['opening']['start'] for s in sounds()['sounds']], [24, 5])
        self.nobody('bb', {**self.marked(4), 'byHand': {'recap': []}}); self.take.main()
        self.assertEqual((show()['files'][0]['recap'], show()['files'][0].get('byHand')), ({'start': 5, 'end': 65}, None)); self.assertEqual([s['sound']['opening']['start'] for s in sounds()['sounds']], [5])
        # Taken back before anybody has seen it, and one that can't be a recap.
        self.nobody('dd', finding(5, recapSound=self.recap_sound(5))); self.nobody('dd', {**self.marked(5), 'byHand': {'recap': []}}); self.nobody('ee', self.marked(6, opening={'recap': [(900, 960)]}))
        self.take.main(); self.assertEqual([r['episode'] for r in show()['recaps']], [4]); self.assertEqual([m['episode'] for m in self.file('data', 'marked.json')], [])

    def test_a_recap_that_does_not_fit(self):
        self.nobody('aa', finding(2, recap={'start': 5, 'end': 65})); self.take.main()
        about = finding(2, wrong=['recap'], refused=[{'kind': 'recap', 'start': 5, 'end': 65, 'source': 'shared-anonymous'}]); self.nobody('bb', about); self.take.main()
        self.assertNotIn('recap', self.file('data', 'anonymous', 'mal-52991.json')['files'][0], 'an even split decides nothing')
        self.nobody('cc', about); self.take.main(); self.assertNotIn('recap', self.file('data', 'anonymous', 'mal-52991.json')['files'][0])
        self.assertEqual([r['kind'] for r in self.file('data', 'refused.json')], ['recap'])

    def test_two_episodes_in_one_file_keep_its_size(self):
        self.nobody('aa', finding(1, size=1_406_601_789)); self.nobody('bb', finding(2, size=1_406_601_789))
        self.take.main()
        self.assertEqual([f.get('size') for f in self.file('data', 'anonymous', 'mal-52991.json')['files']], [1_406_601_789] * 2)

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

    def test_numbers_of_the_tables_come_first(self):
        self.take.write(os.path.join(self.folder.name, 'data', 'numbers.json'), {'52991': {'ids': {'mal': '52991', 'imdb': 'tt22248376', 'tvdb': '424536'}, 'also': {'imdb': ['tt1111111']}}})
        self.take.write(os.path.join(self.folder.name, 'data', 'imdb.json'), {'tt22248376': [{'mal': 52991, 'season': 1}, {'mal': 59978, 'season': 2}]})
        self.nobody('aa', finding(ids={'imdb': 'tt9999999', 'kitsu': '46474'})); self.nobody('aa', {**finding(2), 'show': 'tt22248376', 'ids': {}}); self.nobody('aa', {**finding(), 'show': 'tt0944947', 'ids': {'tmdb': '1399'}})
        self.take.main(); here = self.file('data', 'anonymous', 'mal-52991.json')
        self.assertEqual(here['ids'], {'mal': '52991', 'imdb': 'tt22248376', 'tvdb': '424536', 'kitsu': '46474'}); self.assertEqual(here['also'], {'imdb': ['tt1111111']})
        self.assertEqual(self.file('data', 'anonymous', 'tt22248376.json')['ids'], {'mal': '52991', 'imdb': 'tt22248376', 'tvdb': '424536'}); self.assertEqual(self.file('data', 'anonymous', 'tt0944947.json')['ids'], {'imdb': 'tt0944947', 'tmdb': '1399'})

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
        self.nobody('aa', finding(themes=[{'link': 'https://a.animethemes.moe/X-OP1.ogg', 'seconds': 90, 'signature': shazam()}])); self.take.main()
        self.assertFalse(os.path.exists(os.path.join(self.folder.name, 'data', 'mal')))

    def test_both_formats_of_fingerprints(self):
        """What ShazamKit made stays as it came, for those who read nothing else, and everything is there in Themeprint's."""
        told = lambda kind: self.file('data', kind, 'mal-52991.json'); of = lambda x: [(p['sound']['episode'], p.get('madeFrom')) for p in x['prints']]
        for send in (lambda x: self.account(7, x), lambda x: self.nobody('aa', x)):
            send(finding(1, learned=learned(1))); send(finding(2, learned=learned(2, own()))); send(finding(3, learned=learned(3, base64.b64encode(b'o' * 200).decode())))
        for _ in range(2): self.take.main()
        for kind in ('shared', 'anonymous'):
            x = told(kind); self.assertEqual([(o['sound']['episode'], o['for'], o['sound']['pieces'][0]['signature']) for o in x['openings']], [(1, 'shazam', shazam())])
            self.assertEqual(of(x), [(2, None), (1, 'shazam')], 'the third one is in neither'); self.assertEqual(x['prints'][0]['sound'], learned(2, own()))
            import prints; points = prints.points_of(base64.b64decode(shazam())); self.assertEqual((len(points), points[0], points[-1]), (40, (3, 120), (393, 159)))
            import struct as s; words = s.unpack('<40H', base64.b64decode(x['prints'][1]['sound']['pieces'][0]['signature'])[8:]); self.assertEqual((words[0], words[1]), (3 << 12 | 120, 10 << 12 | 121))
        # Each format has its own four places, and ShazamKit's only what the own ones leave.
        for n in range(4, 12): self.nobody(f'b{n}', finding(n, learned=learned(n, own() if n % 2 else shazam())))
        for _ in range(4): self.take.main()
        x = told('anonymous'); self.assertEqual([o['sound']['episode'] for o in x['openings']], [1, 4, 6, 8]); self.assertEqual(of(x), [(2, None), (5, None), (7, None), (9, None)])
        # Who goes takes both along.
        state['removed'] = ['aa', 'b5']; self.take.main(); x = told('anonymous')
        self.assertEqual([o['sound']['episode'] for o in x['openings']], [4, 6, 8]); self.assertEqual(of(x), [(7, None), (9, None), (4, 'shazam'), (6, 'shazam')]); self.assertEqual(x.get('without'), None)
        # One with nothing but a fingerprint of the own format is there too, and older files get what they miss.
        sys.modules['prints'].main(); self.assertEqual(told('anonymous'), x)
        old = {**x, 'openings': [{k: v for k, v in o.items() if k != 'for'} for o in x['openings']]}; del old['prints']; self.take.write(os.path.join(self.folder.name, 'data', 'anonymous', 'tt1.json'), old)
        sys.modules['prints'].main(); new = self.file('data', 'anonymous', 'tt1.json'); self.assertEqual([o['for'] for o in new['openings']], ['shazam'] * 3); self.assertEqual(of(new), [(n, 'shazam') for n in (4, 6, 8)])

    def test_recaps_in_both_formats(self):
        sounds = lambda: self.file('data', 'recaps', 'anonymous', 'mal-52991-1-2.json')
        for voice, letter, made in (('aa', b'a', own), ('bb', b'b', shazam), ('cc', b'c', own), ('dd', b'd', shazam), ('ee', b'e', own)): self.nobody(voice, finding(2, recapSound=self.recap_sound(2, letter=letter, made=made)))
        for _ in range(3): self.take.main()
        self.assertEqual((len(sounds()['sounds']), [p.get('madeFrom') for p in sounds()['prints']]), (2, [None, None])); state['removed'] = ['aa', 'cc']; self.take.main()
        self.assertEqual((len(sounds()['sounds']), [p.get('madeFrom') for p in sounds()['prints']]), (2, ['shazam', 'shazam'])); self.assertEqual(self.file('data', 'anonymous', 'mal-52991.json')['recaps'], [{'season': 1, 'episode': 2}])
        state['removed'] = ['aa', 'bb', 'cc', 'dd']; self.take.main(); self.assertIsNone(sounds())

    def test_without_Cloudflare_the_rest_goes_on(self):
        self.account(7, finding()); self.nobody('aa', finding(2)); state['down'] = True; self.take.main()
        self.assertEqual(self.times('shared'), [(1, 90)]); self.assertEqual(self.file('votes', 'last.json'), {'issue': 1})
        state['down'] = False; self.take.main(); self.assertEqual(self.times('anonymous'), [(2, 90)])
        del os.environ['OPENINGS_INBOX']; self.take.main(); self.assertEqual(self.file('votes', 'last.json')['anonymous'], 1)

    def test_a_sound_that_starts_a_moment_before_the_picture_is_kept(self):
        one = learned(1); one['pieces'] = [{**one['pieces'][0], 'start': -0.007, 'duration': 200}]
        self.nobody('aa', finding(learned=one)); self.take.main()
        self.assertEqual(self.file('data', 'anonymous', 'mal-52991.json')['openings'][0]['sound']['pieces'][0]['start'], 0)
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

    def test_the_page_knows_when_something_came(self):
        self.nobody('aa', finding()); self.take.main(); first = self.file('data', 'added.json'); self.assertRegex(first['mal-52991'], r'^\d{4}-\d\d-\d\dT\d\d:\d\dZ$')
        self.take.write(self.take.ADDED, {'mal-52991': '2020-01-01T00:00Z', 'mal-1': '2020-01-01T00:00Z'})
        # The same again is nothing new; another episode is.
        self.nobody('bb', finding()); self.take.main(); self.assertEqual(self.file('data', 'added.json')['mal-52991'], '2020-01-01T00:00Z')
        self.nobody('bb', finding(2)); self.take.main(); self.assertEqual({k: v[:4] > '2020' for k, v in self.file('data', 'added.json').items()}, {'mal-52991': True, 'mal-1': False})

    def test_shows_get_the_day_they_came_out(self):
        state['names'] = {'/meta/series/tt0944947.json': {'name': 'A', 'released': '2011-04-17T00:00:00.000Z'}, '/meta/series/tt0944948.json': {'name': 'B', 'videos': [{'season': 0, 'released': '2010-01-01'}, {'season': 1, 'released': '2012-03-05T01:00:00Z'}, {'season': 1, 'released': '2012-03-04T01:00:00Z'}]}}
        for show in ('tt0944947', 'tt0944948'): self.nobody('aa', {**finding(), 'show': show, 'ids': {}})
        self.take.main(); self.assertEqual({k: t['released'] for k, t in self.file('data', 'titles.json').items()}, {'tt0944947': '2011-04-17', 'tt0944948': '2012-03-04'})

    def test_release_days(self):
        spec = importlib.util.spec_from_file_location('days', os.path.join(TOOLS, 'release-days.py')); days = importlib.util.module_from_spec(spec); spec.loader.exec_module(days); today = datetime.date(2026, 12, 26)
        self.take.write(self.take.INDEX, [{'mal': m, 'anilist': a, 'year': y} for m, a, y in ((1, 11, 2026), (2, 12, 2025), (3, 13, 2024), (4, None, 2026), (5, 15, 2026), (6, 16, None), (7, 17, 2027))])
        self.take.write(self.take.TITLES, {'tt0944947': {'imdb': 'tt0944947'}, 'tt0944948': {'imdb': 'tt0944948', 'released': '2020-01-01'}})
        state['names'] = {11: {'year': 2026, 'month': 12, 'day': 20}, 12: {'year': 2025, 'month': 4, 'day': None}, 15: {'year': 2026, 'month': None, 'day': None}, 17: {'year': 2027, 'month': 1, 'day': 7}, '/meta/series/tt0944947.json': {'name': 'A', 'released': '2011-04-17T00:00:00.000Z'}}
        known = {'1': '2026-12-20', '2': '2025-04-01', '7': '2027-01-07', 'tt0944947': '2011-04-17'}
        days.main(today, 0); self.assertEqual(self.file('data', 'released.json'), known); self.assertEqual(state['asked'], [[11, 12, 15, 17], '/meta/series/tt0944947.json'])
        # Asked again are only those without a day and those whose day may still move; without an answer nothing changes.
        state['asked'].clear(); state['down'] = True; days.main(today, 0); self.assertEqual(state['asked'], [[11, 15, 17]]); self.assertEqual(self.file('data', 'released.json'), known)

    def film(self, user, *parts, rule=6, size=9_000_000_000, **more):
        self.account(user, {'format': 1, 'show': 'tt0371746', 'season': 1, 'episode': 1, 'duration': 7561.2, 'size': size, 'title': 'Iron Man', 'ids': {'imdb': 'tt0371746', 'tmdb': '1726'},
                            **({} if more.get('refusedCredits') else {'credits': {'rule': rule, 'parts': [{'start': a, 'end': b} for a, b in parts]}}), **more})
    def film_files(self): return (self.file('data', 'shared', 'tt0371746.json') or {'files': []})['files']

    def test_a_films_credits_come_only_from_the_owner_while_that_is_on(self):
        self.take.CREDITS_FROM_ALL = False; os.environ['GITHUB_REPOSITORY_OWNER_ID'] = '7'; state['names']['/meta/movie/tt0371746.json'] = {'name': 'Iron Man', 'year': '2008', 'type': 'movie'}
        self.film(8, (7042, 7513)); self.take.main(); self.assertEqual(self.film_files(), [])
        self.nobody('aa', {**json.loads(state['issues'][0]['body'][8:-4])}); self.take.main(); self.assertIsNone(self.file('data', 'anonymous', 'tt0371746.json'))
        self.film(7, (7042, 7513), (7550, 7561.2)); self.take.main()
        self.assertEqual(self.film_files()[0]['credits'], {'rule': 6, 'parts': [{'start': 7042, 'end': 7513}, {'start': 7550, 'end': 7561.2}]})
        self.assertNotIn('ending', self.film_files()[0]); self.assertEqual(self.file('data', 'viewers.json'), {'tt0371746': 1})
        # A newer rule takes the place of the older one, another file has its own.
        self.film(7, (7040, 7513), rule=7); self.film(7, rule=7, size=5_000_000_000); self.take.main()
        self.assertEqual([f['credits'] for f in self.film_files()], [{'rule': 7, 'parts': []}, {'rule': 7, 'parts': [{'start': 7040, 'end': 7513}]}])

    def test_credits_from_everybody_when_that_is_on(self):
        self.take.CREDITS_FROM_ALL = True; self.film(8, (7042, 7513)); one = json.loads(state['issues'][0]['body'][8:-4]); self.nobody('aa', one); self.take.main()
        told = {'rule': 6, 'parts': [{'start': 7042, 'end': 7513}]}
        self.assertEqual(self.film_files()[0]['credits'], told); self.assertEqual(self.file('data', 'anonymous', 'tt0371746.json')['files'][0]['credits'], told)
        # Two that don't agree wait for a third.
        self.film(9, wrong=['credits'], refusedCredits=told); self.take.main(); self.assertEqual(self.film_files(), [])
        self.film(10, (7043, 7512)); self.take.main(); self.assertEqual(self.film_files()[0]['credits'], told)

    def test_a_made_up_rule_does_not_beat_the_others(self):
        self.take.CREDITS_FROM_ALL = True
        self.film(8, (7042, 7513), rule=self.take.NEWEST_RULE); self.film(9, (7043, 7512), rule=self.take.NEWEST_RULE); self.film(10, (6000, 6500), rule=9999); self.take.main()
        self.assertEqual(self.film_files()[0]['credits'], {'rule': self.take.NEWEST_RULE, 'parts': [{'start': 7042, 'end': 7513}]})

    def test_credits_that_do_not_fit(self):
        os.environ['GITHUB_REPOSITORY_OWNER_ID'] = '7'; self.film(7, (7000, 7513)); self.take.main()
        wrong = {'rule': 6, 'parts': [{'start': 7000, 'end': 7513}]}
        self.film(7, wrong=['credits'], refusedCredits=wrong); self.take.main()
        self.assertEqual({k: v for k, v in self.film_files()[0].items() if 'redits' in k}, {'wrongCredits': wrong})
        self.film(7, (7042, 7513), rule=7); self.take.main()
        self.assertEqual({k: v for k, v in self.film_files()[0].items() if 'redits' in k}, {'credits': {'rule': 7, 'parts': [{'start': 7042, 'end': 7513}]}})

    def test_an_episodes_credits_go_with_its_opening(self):
        os.environ['GITHUB_REPOSITORY_OWNER_ID'] = '7'; state['names']['/meta/series/tt5290382.json'] = {'name': 'Mindhunter', 'year': '2017', 'type': 'series'}
        one = {**finding(opening=(66, 157)), 'show': 'tt5290382', 'season': 2, 'episode': 4, 'duration': 1320.0, 'ids': {'imdb': 'tt5290382'}, 'credits': {'rule': 7, 'parts': [{'start': 1280, 'end': 1320}]}}
        self.account(7, one); self.take.main(); [f] = self.file('data', 'shared', 'tt5290382.json')['files']
        self.assertEqual((f['opening'], f['credits']), ({'start': 66, 'end': 157}, one['credits']))
        # Said not to fit, the opening stays.
        gone = {k: v for k, v in one.items() if k not in ('credits', 'opening')}
        self.account(7, {**gone, 'wrong': ['credits'], 'refusedCredits': one['credits'], 'refused': [self.refusal(kind='credits', start=1280, end=1320, source='picture', at=1290)]}); self.take.main()
        [f] = self.file('data', 'shared', 'tt5290382.json')['files']; self.assertEqual((f['opening'], f.get('credits'), f['wrongCredits']), ({'start': 66, 'end': 157}, None, one['credits']))
        [page] = self.file('data', 'refused.json'); self.assertEqual((page['season'], page['episode'], page['kind'], page['rule']), (2, 4, 'credits', 7))
        # Too short for any.
        self.account(7, {**one, 'episode': 5, 'duration': 500.0, 'opening': {'start': 66, 'end': 157}, 'credits': {'rule': 7, 'parts': [{'start': 480, 'end': 500}]}}); self.take.main()
        self.assertNotIn('credits', self.file('data', 'shared', 'tt5290382.json')['files'][1])

    def test_credits_that_can_not_be(self):
        os.environ['GITHUB_REPOSITORY_OWNER_ID'] = '7'
        self.film(7, (100, 7513)); self.film(7, (7042, 7513), (7500, 7561)); self.film(7, (7513, 7042)); self.film(7, (7042, 9000)); self.film(7, (7042, 7513), rule='6'); self.film(7, *[(7000 + i * 3, 7001.5 + i * 3) for i in range(13)])
        self.film(7, wrong=['credits'], refusedCredits={'rule': 6}); self.take.main()
        self.assertEqual(self.film_files(), [])

    def refusal(self, **more): return {'kind': 'opening', 'start': 0, 'end': 90, 'source': 'introdb', 'at': 41.5, 'basis': 'paired', 'engine': 'aether', **more}

    def test_what_does_not_fit_is_kept_as_it_was(self):
        one = finding(opening=(300, 390), app='3.7.1'); one['refused'] = [self.refusal(), self.refusal(kind='<b>'), self.refusal(source='https://x'), self.refusal(end='x'), 7]
        self.account(7, one); self.nobody('aa', {**finding(opening=(0, 1)), 'refused': [self.refusal(at=50)]}); self.take.main()
        [kept] = self.file('votes', 'refused.json'); self.assertEqual({k: v for k, v in kept.items() if k not in ('when', 'duration', 'size')}, {'by': '7', 'show': 'mal-52991', 'season': 1, 'episode': 1, 'app': '3.7.1', **self.refusal()})
        self.assertEqual([r['by'] for r in self.file('votes', 'refused-anonymous.json')], ['aa'])
        [page] = self.file('data', 'refused.json'); self.assertEqual((page['times'], page['now']), (2, {'start': 300, 'end': 390})); self.assertNotIn('by', page)
        # Said again it is there once, and a blocked sender's goes away.
        self.account(7, one); state['removed'] = ['aa']; self.take.main()
        self.assertEqual([len(self.file('votes', f)) for f in ('refused.json', 'refused-anonymous.json')], [1, 0]); self.assertEqual(self.file('data', 'refused.json')[0]['times'], 1)

    def test_only_a_refusal_is_no_voice(self):
        self.nobody('aa', {**finding(opening=(0, 1)), 'refused': [self.refusal()]}); self.take.main()
        self.assertEqual(len(self.file('data', 'refused.json')), 1); self.assertIsNone(self.file('data', 'anonymous', 'mal-52991.json'))

    def test_refused_credits_taken_back(self):
        parts = {'rule': 7, 'parts': [{'start': 7000, 'end': 7513}]}; said = [self.refusal(kind='credits', start=7000, end=7513, source='picture', at=7100)]
        self.film(8, wrong=['credits'], refusedCredits=parts, refused=said, looks='QUJD' * 20); self.take.main()
        with open(os.path.join(self.folder.name, 'votes', 'looks', 'tt0371746-9000000000.txt')) as f: self.assertEqual(f.read(), 'QUJD' * 20 + '\n')
        self.film(9, wrong=['credits'], refusedCredits=parts, refused=said, size=5_000_000_000, looks='../x'); self.take.main(); self.assertEqual(len(os.listdir(os.path.join(self.folder.name, 'votes', 'looks'))), 1); self.film(9, (7000, 7513), rule=7, size=5_000_000_000); self.take.main()
        self.assertEqual({k: self.file('data', 'refused.json')[0][k] for k in ('kind', 'rule', 'source', 'at')}, {'kind': 'credits', 'rule': 7, 'source': 'picture', 'at': 7100})
        self.film(8, (7000, 7513), rule=7); self.take.main(); self.assertEqual(self.file('data', 'refused.json'), [])
        self.assertEqual(os.listdir(os.path.join(self.folder.name, 'votes', 'looks')), [], 'of no use any more')

    def marked(self, episode=1, opening=None, **more):
        """Only what was set by hand: Nuvio itself found nothing."""
        one = finding(episode, **more); del one['opening']; return {**one, 'byHand': {k: [{'start': a, 'end': b} for a, b in parts] for k, parts in (opening or {}).items()}}
    def one_file(self, kind='anonymous', show='mal-52991'): return ((self.file('data', kind, show + '.json') or {'files': []})['files'] or [None])[0]

    def test_set_by_hand_goes_before_what_was_measured(self):
        for voice in ('aa', 'bb', 'cc'): self.nobody(voice, finding(ending={'start': 1290, 'end': 1380}, nameHash='a' * 64))
        self.nobody('dd', self.marked(opening={'opening': [(100, 190)]})); self.take.main(); f = self.one_file()
        self.assertEqual((f['opening'], f['ending'], f['byHand']), ({'start': 100, 'end': 190}, {'start': 1290, 'end': 1380}, {'opening': 1}))
        self.assertNotIn('dd', json.dumps(f)); self.assertEqual(self.file('data', 'viewers.json'), {'mal-52991': 1})
        [m] = self.file('data', 'marked.json'); self.assertRegex(m.pop('when'), r'^\d{4}-\d\d-\d\dT\d\d:\d\dZ$')
        self.assertEqual(m, {'show': 'mal-52991', 'season': 1, 'episode': 1, 'duration': 1440, 'size': 500_000_000, 'kind': 'opening', 'parts': [{'start': 100, 'end': 190}], 'times': 1})
        # Somebody else's a moment beside it is the same; the measured one is back when both are taken back.
        self.nobody('ee', self.marked(opening={'opening': [(102, 188)]})); self.take.main(); self.assertEqual((self.one_file()['opening']['start'], self.one_file()['byHand'], self.file('data', 'marked.json')[0]['times']), (100, {'opening': 2}, 2))
        for voice in ('dd', 'ee'): self.nobody(voice, self.marked(opening={'opening': []}))
        self.take.main(); f = self.one_file(); self.assertEqual((f['opening']['start'], f.get('byHand')), (90, None)); self.assertEqual(self.file('data', 'marked.json'), [])

    def test_only_by_hand_is_enough_for_a_file(self):
        self.nobody('aa', self.marked(4, {'opening': [(100, 190)], 'ending': [(1290, 1380)]})); self.account(7, self.marked(5, {'ending': [(1300, 1440)]})); self.take.main(); f = self.one_file()
        self.assertEqual((f['episode'], f['opening'], f['ending'], f['byHand']), (4, {'start': 100, 'end': 190}, {'start': 1290, 'end': 1380}, {'opening': 1, 'ending': 1})); self.assertEqual(self.one_file('shared')['byHand'], {'ending': 1})
        self.assertEqual([m['episode'] for m in sorted(self.file('data', 'marked.json'), key=lambda m: m['episode'])], [4, 4, 5])
        self.nobody('aa', self.marked(4, {'opening': [], 'ending': []})); self.take.main(); self.assertIsNone(self.file('data', 'anonymous', 'mal-52991.json')); self.assertIsNone(self.file('votes', 'anonymous', 'mal-52991.json'))

    def test_two_who_set_another_time_wait_for_a_third(self):
        self.nobody('aa', finding()); self.nobody('bb', self.marked(opening={'opening': [(100, 190)]})); self.nobody('cc', self.marked(opening={'opening': [(130, 220)]})); self.take.main()
        self.assertEqual((self.one_file()['opening']['start'], self.one_file().get('byHand')), (90, None)); self.assertEqual(len(self.file('data', 'marked.json')), 2, 'the page shows both')
        self.nobody('dd', self.marked(opening={'opening': [(131, 221)]})); self.take.main(); self.assertEqual((self.one_file()['opening']['start'], self.one_file()['byHand']), (130, {'opening': 2}))

    def test_by_hand_that_does_not_fit(self):
        self.nobody('aa', finding()); self.nobody('bb', self.marked(opening={'opening': [(300, 390)]})); self.take.main(); self.assertEqual(self.one_file()['opening']['start'], 300)
        self.nobody('cc', {**self.marked(), 'wrong': ['opening'], 'refused': [self.refusal(start=300, end=390, source='by-hand-anonymous')]}); self.take.main()
        self.assertEqual((self.one_file()['opening']['start'], self.one_file().get('byHand')), (90, None), 'the measured one is not what they refused')
        self.assertEqual([r['source'] for r in self.file('data', 'refused.json')], ['by-hand-anonymous'])
        state['removed'] = ['cc']; self.take.main(); self.assertEqual(self.one_file()['byHand'], {'opening': 1}); state['removed'] = ['bb', 'cc']; self.take.main(); self.assertNotIn('byHand', self.one_file())

    def test_a_scene_in_an_ending_set_by_hand(self):
        parts = [(1200, 1230), (1260, 1440)]; told = [{'start': a, 'end': b} for a, b in parts]
        self.nobody('aa', finding(ending={'start': 1200, 'end': 1290})); self.nobody('bb', {**self.marked(opening={'ending': parts}), 'refused': [self.refusal(kind='ending', start=1200, end=1290, source='sound')]}); self.take.main(); f = self.one_file()
        self.assertEqual((f.get('ending'), f['credits'], f['byHand']), (None, {'rule': self.take.NEWEST_RULE, 'parts': told}, {'ending': 1}))
        [r] = self.file('data', 'refused.json'); self.assertEqual((r['kind'], r['now']), ('ending', told[0])); self.assertNotIn('marked', r)
        # Said not to fit under the name it has there; and taken back, with the refusal that came along.
        self.nobody('cc', {**self.marked(), 'refused': [self.refusal(kind='credits', start=1200, end=1230, source='by-hand-anonymous')]}); self.take.main(); self.assertEqual(self.one_file()['ending']['end'], 1290)
        self.nobody('bb', self.marked(opening={'ending': []})); self.take.main(); self.assertEqual([r['source'] for r in self.file('data', 'refused.json')], ['by-hand-anonymous'])
        # The picture's ending is refused as credits, and goes with the mark as well.
        self.nobody('dd', {**self.marked(2, {'ending': [(1300, 1440)]}), 'refused': [self.refusal(kind='credits', start=1200, end=1440, source='picture')]}); self.take.main(); self.assertEqual([r.get('now') for r in self.file('data', 'refused.json') if r['source'] == 'picture'], [{'start': 1300, 'end': 1440}])
        self.nobody('dd', self.marked(2, {'ending': []})); self.take.main(); self.assertEqual(len(self.file('data', 'refused.json')), 1)

    def test_a_films_credits_by_hand(self):
        state['names']['/meta/movie/tt0371746.json'] = {'name': 'Iron Man', 'year': '2008', 'type': 'movie'}; os.environ['GITHUB_REPOSITORY_OWNER_ID'] = '7'
        self.film(7, (7000, 7513), rule=self.take.NEWEST_RULE); film = json.loads(state['issues'][0]['body'][8:-4]); del film['credits']
        self.account(9, {**film, 'byHand': {'credits': [{'start': 7042, 'end': 7561.2}]}}); self.take.main(); [f] = self.film_files()
        self.assertEqual((f['credits']['parts'], f['byHand']), ([{'start': 7042, 'end': 7561.2}], {'credits': 1})); self.assertEqual(self.file('data', 'marked.json')[0]['kind'], 'credits')
        # A newer rule doesn't take its place.
        self.take.NEWEST_RULE += 1; self.film(7, (7000, 7513), rule=self.take.NEWEST_RULE); self.take.main(); self.assertEqual(self.film_files()[0]['credits'], {'rule': self.take.NEWEST_RULE, 'parts': [{'start': 7042, 'end': 7561.2}]})

    def test_by_hand_that_can_not_be(self):
        for hand in (5, {'opening': 5}, {'opening': [(1, 2)]}, {'opening': [{'start': 900, 'end': 990}]}, {'opening': [{'start': 0, 'end': 600}]}, {'opening': [{'start': 0, 'end': 50}, {'start': 60, 'end': 90}]}, {'opening': [{'start': 90, 'end': 92}]},
                     {'ending': [{'start': 100, 'end': 200}]}, {'ending': [{'start': 1300, 'end': 1400}, {'start': 1350, 'end': 1440}]}, {'ending': [{'start': 1300, 'end': 2000}]}, {'<b>': [{'start': 100, 'end': 190}]}):
            self.nobody('aa', {**self.marked(), 'byHand': hand})
        self.take.main(); self.assertIsNone(self.file('data', 'anonymous', 'mal-52991.json')); self.assertIsNone(self.file('data', 'marked.json'))

    def none(self, *kinds, **more):
        x = {k: v for k, v in finding(1).items() if k not in ('opening', 'size')}; return {**x, 'without': list(kinds), **more}
    def without(self, kind='anonymous', show='mal-52991'): return (self.file('data', kind, show + '.json') or {}).get('without')

    def test_what_sent_it(self):
        phone = lambda episode, **more: finding(episode, size=None, nameHash=f'{episode}' * 64, **more)
        self.nobody('aa', phone(1, platform='android', learned=learned(1))); self.nobody('bb', phone(1, app='3.6.2')); self.nobody('cc', phone(2, app='Nuvio + IPTV 1.2.1'))
        self.nobody('dd', phone(3, app='3.6.2', learned=learned(3))); self.nobody('ee', phone(4, platform='<b>'))
        for _ in range(3): self.take.main()
        said, told = self.file('votes', 'anonymous', 'mal-52991.json'), self.file('data', 'anonymous', 'mal-52991.json')
        self.assertEqual([f.get('from') for f in said['files']], [{'aa': 'android'}, {'cc': 'android'}, None, None])
        self.assertEqual([f.get('from') for f in told['files']], [['android'], ['android'], None, None])
        self.assertEqual([(o['sound']['episode'], o.get('from')) for o in told['openings']], [(1, 'android'), (3, None)])
        self.assertNotIn('from', told['files'][0]['opening'])
        spec = importlib.util.spec_from_file_location('sent', os.path.join(TOOLS, 'sent-from.py')); sent = importlib.util.module_from_spec(spec); spec.loader.exec_module(sent)
        files, sounds, _ = sent.sent_from('android')
        self.assertEqual([(way, show, f['episode'], len(f['opening'])) for way, show, f in files], [('anonymous', 'mal-52991', 1, 1), ('anonymous', 'mal-52991', 2, 1)])
        self.assertEqual([o['sound']['episode'] for _, _, o in sounds], [1]); self.assertEqual(sent.sent_from('tvos'), ([], [], []))
        # Who is silenced takes it along.
        state['removed'] = ['aa']; self.take.main()
        self.assertEqual([f.get('from') for f in self.file('votes', 'anonymous', 'mal-52991.json')['files']], [None, {'cc': 'android'}, None, None])
        self.assertEqual(len(sent.sent_from('android')[1]), 0)

    def test_when_it_was_taken(self):
        phone = lambda episode, **more: finding(episode, size=None, nameHash=f'{episode}' * 64, **more)
        def at(hour): self.take.clock = lambda: f'2027-01-02T{hour}:00Z'; self.take.main()
        said = lambda: [f['when'] for f in self.file('votes', 'anonymous', 'mal-52991.json')['files']]
        told = lambda: self.file('data', 'anonymous', 'mal-52991.json')
        self.nobody('aa', phone(1, learned=learned(1))); at(10); self.assertEqual(said(), [{'aa': '2027-01-02T10:00Z'}])
        # Another voice has its own. Saying the same again isn't news, something else is.
        self.nobody('bb', phone(1)); at(11); self.nobody('aa', phone(1, learned=learned(1))); at(12)
        self.assertEqual(said(), [{'aa': '2027-01-02T10:00Z', 'bb': '2027-01-02T11:00Z'}]); self.assertEqual(told()['files'][0]['when'], '2027-01-02T11:00Z')
        self.nobody('aa', phone(1, opening=(95, 185))); at(13); self.assertEqual(said()[0]['aa'], '2027-01-02T13:00Z')
        self.nobody('bb', phone(1, byHand={'opening': [{'start': 60, 'end': 150}]})); at(14); self.assertEqual(said()[0]['bb'], '2027-01-02T14:00Z')
        self.assertEqual([o['when'] for o in told()['openings']], ['2027-01-02T10:00Z'], 'the sound is the one from ten')
        # So has an account. Those from before this was kept get no time by being read.
        self.account(7, finding(2)); at(15); self.assertEqual(self.file('votes', 'mal-52991.json')[0]['when'], {'7': '2027-01-02T15:00Z'})
        self.account(7, {**finding(2), 'learned': learned(2)}); at(16); self.assertEqual([o['when'] for o in self.file('data', 'shared', 'mal-52991.json')['openings']], ['2027-01-02T16:00Z'])
        spec = importlib.util.spec_from_file_location('sent', os.path.join(TOOLS, 'sent-from.py')); sent = importlib.util.module_from_spec(spec); spec.loader.exec_module(sent)
        self.assertEqual([when for when, *_ in sent.lines('all')], [f'2027-01-02T{h}:00Z' for h in (16, 15, 14, 13, 10)])
        state['removed'] = ['bb']; at(17); self.assertEqual(said(), [{'aa': '2027-01-02T13:00Z'}])

    def test_what_sent_what_viewers_said(self):
        """Times set by hand, times that don't fit and seasons without an opening."""
        wrong = [{'kind': 'ending', 'start': 1300, 'end': 1390, 'source': 'sound', 'at': 1310, 'engine': 'ExoPlayer'}]; mark = {'opening': [{'start': 60, 'end': 150}]}
        phone = lambda episode, **more: finding(episode, size=None, nameHash=f'{episode}' * 64, **more)
        self.nobody('aa', phone(1, platform='android', byHand=mark)); self.nobody('bb', phone(1, byHand=mark)); self.nobody('aa', phone(2, platform='android', refused=wrong)); self.nobody('bb', phone(2, refused=wrong))
        self.nobody('aa', self.none('opening', platform='android')); self.nobody('bb', self.none('opening', season=2))
        for _ in range(2): self.take.main()
        self.assertEqual([(m['times'], m.get('from')) for m in self.file('data', 'marked.json')], [(2, ['android'])])
        self.assertEqual([(r['times'], r.get('from')) for r in self.file('data', 'refused.json')], [(2, ['android'])])
        self.assertEqual([(r['by'], r.get('from')) for r in self.file('votes', 'refused-anonymous.json')], [('aa', 'android'), ('bb', None)])
        self.assertEqual(self.file('votes', 'without-anonymous.json'), {'mal-52991': {'1': {'aa': {'from': 'android', 'when': '2027-01-02T10:00Z'}}, '2': {'bb': {'when': '2027-01-02T10:00Z'}}}}); self.assertEqual(self.without(), {'2': 1}, 'season 1 has one by hand')
        spec = importlib.util.spec_from_file_location('sent', os.path.join(TOOLS, 'sent-from.py')); sent = importlib.util.module_from_spec(spec); spec.loader.exec_module(sent)
        self.assertEqual([len(f['byHand']['opening']) for _, _, f in sent.sent_from('android')[0] if f.get('byHand')], [1])
        refused, without = sent.said_from('android'); self.assertEqual((len(refused), without), (1, [('mal-52991', '1', 'android', '2027-01-02T10:00Z')]))
        self.assertEqual(refused[0]['when'], '2027-01-02T10:00Z')
        # Another voice from a device that says what it is joins one that didn't.
        self.nobody('cc', self.none('opening', season=2, platform='android')); self.take.main()
        self.assertEqual(self.file('votes', 'without-anonymous.json')['mal-52991']['2'], {'bb': {'when': '2027-01-02T10:00Z'}, 'cc': {'from': 'android', 'when': '2027-01-02T10:00Z'}}); self.assertEqual(self.without()['2'], 2)
        self.nobody('cc', self.none(season=2, platform='android')); self.take.main(); self.assertEqual(self.file('votes', 'without-anonymous.json')['mal-52991']['2'], {'bb': {'when': '2027-01-02T10:00Z'}})

    def test_a_season_without_an_opening(self):
        self.nobody('aa', self.none('opening')); self.take.main(); self.assertEqual(self.without(), {'1': 1})
        # Said twice it is still one voice; another season is another matter.
        self.nobody('aa', self.none('opening')); self.nobody('bb', self.none('opening')); self.nobody('cc', self.none('opening', season=2)); self.account(7, self.none('opening')); self.take.main()
        self.assertEqual((self.without(), self.without('shared')), ({'1': 2, '2': 1}, {'1': 1})); self.assertNotIn('aa', json.dumps(self.file('data', 'anonymous', 'mal-52991.json')))
        self.assertEqual((self.file('data', 'viewers.json'), self.file('data', 'titles.json')), ({}, None), 'there is nothing the page could show')
        self.nobody('bb', self.none()); state['removed'] = ['cc']; self.take.main(); self.assertEqual(self.without(), {'1': 1})
        self.nobody('aa', self.none()); self.take.main(); self.assertIsNone(self.file('data', 'anonymous', 'mal-52991.json')); self.assertEqual(self.without('shared'), {'1': 1})

    def test_nobody_is_believed_where_an_opening_is_known(self):
        self.nobody('aa', self.none('opening')); self.nobody('bb', self.none('opening')); self.take.main(); self.assertEqual(self.without(), {'1': 2})
        self.nobody('cc', finding(4)); self.take.main(); self.assertIsNone(self.without()); self.assertEqual(self.times('anonymous'), [(4, 90)])
        # What they said comes back when that one goes.
        state['removed'] = ['cc']; self.take.main(); self.assertEqual((self.without(), self.times('anonymous')), ({'1': 2}, []))

    def test_an_episode_without_an_opening(self):
        def says(*kinds, episode): x = self.none(episode=episode); del x['without']; return {**x, 'withoutEpisode': list(kinds)}
        self.nobody('aa', says('opening', episode=1)); self.nobody('bb', says('opening', episode=1)); self.nobody('bb', says('opening', episode=12)); self.nobody('cc', self.none('opening')); self.take.main()
        self.assertEqual(self.without(), {'1': 1, '1:1': 2, '1:12': 1}, 'an episode is not a season')
        # The season's opening says nothing about an episode, only that episode's own does.
        self.nobody('dd', finding(4)); self.take.main(); self.assertEqual(self.without(), {'1:1': 2, '1:12': 1})
        self.nobody('dd', finding(1)); self.take.main(); self.assertEqual(self.without(), {'1:12': 1})
        self.nobody('bb', says(episode=12)); self.take.main(); self.assertIsNone(self.without())
        self.assertEqual(self.file('votes', 'without-anonymous.json')['mal-52991'], {'1': {'cc': {'when': '2027-01-02T10:00Z'}}, '1:1': {v: {'when': '2027-01-02T10:00Z'} for v in ('aa', 'bb')}})

    def test_without_that_can_not_be(self):
        for no in (5, 'opening', {'opening': 1}, None): self.nobody('aa', {**self.none(), 'without': no, 'withoutEpisode': no})
        self.nobody('bb', self.none('<b>', 'ending')); self.take.main(); self.assertIsNone(self.file('votes', 'without-anonymous.json')); self.assertIsNone(self.file('data', 'anonymous', 'mal-52991.json'))

if __name__ == '__main__': unittest.main()
