"""The database and as much of GitHub as sharing needs, on this Mac, for trying the app out:
  python3 tools/test-server.py [port, 8798] [folder of the database, this one]
Start Nuvio with -nuvio.openings.site '"http://127.0.0.1:8798"' -nuvio.openings.github '"http://127.0.0.1:8798"'
and open http://127.0.0.1:8798/login/device to let it sign in. Every issue is put into the folder at once.
Without an account: node cloudflare/on-this-mac.mjs, Nuvio with -nuvio.openings.inbox '"http://127.0.0.1:8799"', and then
  OPENINGS_ROOT=folder GITHUB_API_URL=http://127.0.0.1:8798 GITHUB_REPOSITORY=test/openings GITHUB_TOKEN=x \\
  OPENINGS_INBOX=http://127.0.0.1:8799 OPENINGS_READ_KEY=read python3 tools/take-contributions.py"""
import http.server, json, os, subprocess, sys, tempfile, time, urllib.parse
TOOLS = os.path.dirname(os.path.abspath(__file__)); PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8798
ROOT = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.dirname(TOOLS)
state = {'allowed': False, 'tokens': 0, 'issues': 0}

class Server(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a): super().__init__(*a, directory=ROOT)
    def answer(self, thing, status=200):
        data = json.dumps(thing).encode(); self.send_response(status); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
    def body(self): return self.rfile.read(min(int(self.headers.get('Content-Length') or 0), 2_000_000))
    def signed_in(self): return self.headers.get('Authorization') == f'Bearer test-{state["tokens"]}'
    def do_GET(self):
        if self.path.startswith('/data/'): super().do_GET()
        elif self.path == '/login/device': state['allowed'] = True; self.answer({'signed in': True})
        elif self.path == '/user': self.answer({'login': 'viewer', 'id': 1}) if self.signed_in() else self.answer({}, 401)
        # Every one is taken at once, so there are none to ask for.
        elif self.path.startswith('/repos/test/openings/issues'): self.answer([])
        else: self.send_error(404)
    def do_POST(self):
        body = self.body(); form = dict(urllib.parse.parse_qsl(body.decode()))
        if self.path == '/login/device/code':
            state['allowed'] = False
            self.answer({'device_code': 'test', 'user_code': 'TEST-CODE', 'verification_uri': f'http://127.0.0.1:{PORT}/login/device', 'expires_in': 900, 'interval': 2})
        elif self.path == '/login/oauth/access_token':
            if form.get('grant_type') != 'refresh_token' and not state['allowed']: return self.answer({'error': 'authorization_pending'})
            # Ends soon, so that renewing is tried as well.
            state['tokens'] += 1; self.answer({'access_token': f'test-{state["tokens"]}', 'refresh_token': 'test', 'expires_in': 90, 'token_type': 'bearer', 'scope': ''})
        elif self.path == '/repos/test/openings/issues':
            if not self.signed_in(): return self.answer({}, 401)
            state['issues'] += 1; issue = json.loads(body)
            with tempfile.TemporaryDirectory() as folder:
                with open(os.path.join(folder, 'issue.json'), 'w') as f: json.dump({**issue, 'user': 1}, f)
                done = subprocess.run([sys.executable, os.path.join(TOOLS, 'take-contributions.py'), '--folder', folder], env={**os.environ, 'OPENINGS_ROOT': ROOT}, capture_output=True, text=True)
            print(issue['title'], len(issue['body']), 'characters:', done.stdout.strip(), done.stderr[-300:], flush=True); self.answer({'number': state['issues'], 'state': 'open'}, 201)
        else: self.send_error(404)
    def do_PATCH(self): self.body(); self.answer({'state': 'closed'}) if self.signed_in() else self.answer({}, 401)
    def log_message(self, form, *a): print(time.strftime('%H:%M:%S'), self.command, self.path, a[1] if len(a) > 1 else '', flush=True)

http.server.ThreadingHTTPServer(('127.0.0.1', PORT), Server).serve_forever()
