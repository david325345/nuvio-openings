"""The numbers at other sites, from the tables to every record:  python3 tools/test_numbers.py
The tables, Wikidata and Cinemeta are stood in for by a small server here."""
import http.server, importlib.util, json, os, sys, tempfile, threading, unittest, urllib.parse
TOOLS = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, TOOLS)
state = {}

class Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = urllib.parse.unquote(self.path.split('?')[0]); state['asked'].append(path); thing = state['answers'].get(path)
        if thing is None and path.startswith('/catalog/'): thing = {'metas': []}
        self.send_response(200 if thing is not None else 404); self.end_headers()
        if thing is not None: self.wfile.write(json.dumps(thing).encode())
    def log_message(self, *a): pass

def row(mal, anilist, **more): return {'type': 'TV', 'mal_id': mal, 'anilist_id': anilist, **more}
def meta(name, year, **more): return {'meta': {'name': name, 'releaseInfo': str(year), **more}}

class Numbers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Server); threading.Thread(target=cls.server.serve_forever, daemon=True).start(); cls.at = f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls): cls.server.shutdown(); cls.server.server_close()
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(); state.update(asked=[], answers={'/fribb': [], '/anibridge': {'$meta': {}}, '/wikidata': {'results': {'bindings': []}}})
        os.environ.update(OPENINGS_ROOT=self.folder.name, CINEMETA=self.at, FRIBB=self.at + '/fribb', ANIBRIDGE=self.at + '/anibridge', WIKIDATA=self.at + '/wikidata')
        for name in ('anime_file', 'find'): sys.modules.pop(name, None)
        spec = importlib.util.spec_from_file_location('find', os.path.join(TOOLS, 'find-numbers.py')); self.find = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.find)
        self.lines = []
    def tearDown(self): self.folder.cleanup()
    def file(self, *path):
        path = os.path.join(self.folder.name, 'data', *path)
        if os.path.exists(path):
            with open(path) as f: return json.load(f)
    def anime(self, mal, title, year=2015, **own):
        of = {'title': {'romaji': title, 'english': None, 'native': None}, 'synonyms': [], 'year': year, 'season': 'FALL', 'themes': [], 'resourcesV2': [{'site': k, 'externalId': v} for k, v in own.items()]}
        self.find.write(os.path.join(self.find.MAL, f'{mal}.json'), {'format': 2, 'anime': of, 'sounds': {'1': {'signature': 'x'}}})
        self.lines.append({'mal': mal, 'title': title, 'english': None, 'native': None, 'synonyms': [], 'year': year, 'season': 'FALL', 'songs': [], 'anilist': own.get('ANILIST'), 'anidb': None, 'kitsu': own.get('KITSU')}); self.find.write(self.find.INDEX, self.lines)
    def wikidata(self, *rows): state['answers']['/wikidata'] = {'results': {'bindings': [{k: {'value': str(v)} for k, v in r.items()} for r in rows]}}
    def ids(self, mal): return self.file('mal', f'{mal}.json')['ids']

    def test_every_record_gets_them(self):
        self.anime(1, 'One', ANILIST=11); self.anime(2, 'One 2nd Season', ANILIST=12)
        state['answers']['/fribb'] = [row(1, 11, imdb_id=['tt0000001', 'tt0000009'], themoviedb_id={'tv': 5}, tvdb_id=7, season={'tvdb': 1, 'tmdb': 1}, kitsu_id=21), row(2, 12, imdb_id=['tt0000001'], themoviedb_id={'tv': 5}, tvdb_id=7, season={'tvdb': 1}, episode_offset={'tvdb': 12})]
        self.find.write(os.path.join(self.find.DATA, 'anonymous', 'mal-1.json'), {'files': [{'season': 1}], 'openings': [], 'ids': {'imdb': 'tt0000005', 'x': 'y'}})
        self.find.write(os.path.join(self.find.DATA, 'shared', 'tt0000001.json'), {'files': [{'season': 1}], 'openings': [], 'ids': {'imdb': 'tt0000001'}})
        self.find.main()
        self.assertEqual(self.ids(1), {'mal': '1', 'anilist': '11', 'kitsu': '21', 'imdb': 'tt0000001', 'tmdb': '5', 'tmdbKind': 'tv', 'tvdb': '7', 'tvdbSeason': '1', 'tmdbSeason': '1'})
        self.assertEqual(self.file('mal', '1.json')['also'], {'imdb': ['tt0000009']}); self.assertEqual(self.file('mal', '1.json')['sounds'], {'1': {'signature': 'x'}})
        self.assertEqual(self.file('imdb.json'), {'tt0000001': [{'mal': 1, 'season': 1}, {'mal': 2, 'season': 1, 'offset': 12}], 'tt0000009': [{'mal': 1}]})
        self.assertEqual([(a['mal'], a['imdb'], a['kitsu']) for a in self.file('index.json')], [(2, 'tt0000001', None), (1, 'tt0000001', 21)]); self.assertEqual(self.file('ids.json')['kitsu'], {'21': 1})
        self.assertEqual(self.file('anonymous', 'mal-1.json')['ids'], {**self.ids(1), 'x': 'y'})
        # Two anime are its first season there, so only what they have in common is sure.
        self.assertEqual(self.file('shared', 'tt0000001.json')['ids'], {'imdb': 'tt0000001', 'tmdb': '5', 'tmdbKind': 'tv', 'tvdb': '7', 'tvdbSeason': '1'})
        before = {d: self.file(*d.split('/')) for d in ('numbers.json', 'mal/1.json', 'index.json', 'shared/tt0000001.json')}; self.find.main(); self.assertEqual({d: self.file(*d.split('/')) for d in before}, before)

    def test_a_season_known_only_by_thetvdb_has_the_shows_imdb_number(self):
        self.anime(1, 'One'); self.anime(2, 'Two'); self.anime(3, 'Film')
        state['answers']['/fribb'] = [row(1, 11, imdb_id=['tt0000001'], tvdb_id=7), row(2, 12), {**row(3, 13), 'type': 'MOVIE'}]
        state['answers']['/anibridge'] = {'anilist:12': {'tvdb_show:7:s2': {'1-12': '1-12'}}, 'anilist:13': {'tvdb_show:7:s0': {'1': '4'}, 'imdb_movie:tt0000003': {}, 'tmdb_movie:33': {}}, 'anilist:14': {'mal:4': {}}}
        self.find.main(); self.assertEqual(self.ids(2)['imdb'], 'tt0000001'); self.assertEqual((self.ids(3)['imdb'], self.ids(3)['tmdb'], self.ids(3)['tmdbKind']), ('tt0000003', '33', 'movie'))

    def test_wikidata_is_believed_when_name_or_year_fit(self):
        for mal, name in ((1, 'Bleach'), (2, 'Bleach: Last War'), (3, 'Nagatoro')): self.anime(mal, name)
        state['answers']['/fribb'] = [row(1, 11), row(2, 12, imdb_id=['tt0000001']), row(3, 13, imdb_id=['tt0000003'])]
        self.wikidata({'mal': 1, 'imdb': 'tt0000001', 'tv': 5}, {'mal': 2, 'imdb': 'tt0000002'}, {'mal': 3, 'imdb': 'tt0000004', 'tvdb': 9})
        state['answers'].update({'/meta/series/tt0000001.json': meta('Bleach', 2015), '/meta/series/tt0000002.json': meta('Bleach: Last War', 2015), '/meta/movie/tt0000004.json': meta('Heist', 2011)})
        self.find.main(); self.assertEqual((self.ids(1)['imdb'], self.ids(1)['tmdb']), ('tt0000001', '5')); self.assertEqual(self.file('mal', '2.json')['also'], {'imdb': ['tt0000002']})
        self.assertEqual(self.ids(3)['imdb'], 'tt0000003'); self.assertNotIn('also', self.file('mal', '3.json'))
        state['asked'].clear(); self.find.main(); self.assertNotIn('/meta/series/tt0000001.json', state['asked'], 'asked only once'); self.assertEqual(self.ids(1)['imdb'], 'tt0000001')

    def test_the_tables_win_unless_they_took_another_anime(self):
        self.anime(1, 'One', ANILIST=11, KITSU=9); self.anime(2, 'Two', ANILIST=12, KITSU=22)
        state['answers']['/fribb'] = [row(1, 11, kitsu_id=21), row(2, 99, kitsu_id=98, anidb_id=97)]
        self.find.main(); self.assertEqual(self.ids(1)['kitsu'], '21'); self.assertEqual((self.ids(2)['anilist'], self.ids(2)['kitsu']), ('12', '22'))

    def test_by_hand_wins_and_new_ones_are_looked_for_by_name(self):
        now = self.find.datetime.date.today().year
        for mal, name, year in ((1, 'Old', 1999), (2, 'New One', now), (3, 'Real People', now), (4, 'By Hand', now)): self.anime(mal, name, year)
        state['answers']['/fribb'] = [row(1, 11), row(2, 12), row(3, 13), row(4, 14, imdb_id=['tt0000004'])]
        self.find.write(os.path.join(self.find.DATA, 'by-hand.json'), {'4': {'imdb': 'tt0000044'}})
        state['answers'].update({'/catalog/series/top/search=New One.json': {'metas': [{'id': 'tt0000002', 'name': 'New One', 'releaseInfo': f'{now}-'}, {'id': 'tt0000022', 'name': 'New One', 'releaseInfo': '1980'}]}, '/meta/series/tt0000002.json': meta('New One', now),
                                 '/catalog/series/top/search=Real People.json': {'metas': [{'id': 'tt0000003', 'name': 'Real People', 'releaseInfo': str(now)}]}, '/meta/series/tt0000003.json': meta('Real People', now, genres=['Drama'])})
        self.find.main(); self.assertEqual([self.ids(m).get('imdb') for m in (1, 2, 3, 4)], [None, 'tt0000002', None, 'tt0000044']); self.assertNotIn('/catalog/series/top/search=Old.json', state['asked'])
        state['answers'].pop('/catalog/series/top/search=New One.json'); self.find.main(); self.assertEqual(self.ids(2)['imdb'], 'tt0000002', 'what was found stays')

    def test_half_a_table_changes_nothing(self):
        self.anime(1, 'One'); self.anime(2, 'Two'); state['answers']['/fribb'] = [row(1, 11, imdb_id=['tt0000001'])]
        with self.assertRaises(SystemExit): self.find.main()
        self.assertIsNone(self.file('numbers.json')); self.assertNotIn('ids', self.file('mal', '1.json'))

if __name__ == '__main__': unittest.main()
