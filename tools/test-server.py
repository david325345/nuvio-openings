"""The database on this Mac, for trying the app out: serves the folder and keeps what is sent to /contribute.
  python3 tools/test-server.py [port, 8798]"""
import hashlib, http.server, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); INBOX = os.path.join(ROOT, 'work/inbox')

class Server(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a): super().__init__(*a, directory=ROOT)
    def do_GET(self):
        if self.path.startswith('/data/'): super().do_GET()
        else: self.send_error(404)
    def do_POST(self):
        size = int(self.headers.get('Content-Length') or 0)
        if self.path != '/contribute' or not 0 < size <= 2_000_000: return self.send_error(400)
        body = self.rfile.read(size); os.makedirs(INBOX, exist_ok=True)
        open(os.path.join(INBOX, hashlib.sha256(body).hexdigest()[:16] + '.json'), 'wb').write(body)
        self.send_response(204); self.end_headers()
    def log_message(self, form, *a): print(time.strftime('%H:%M:%S'), self.command, self.path, a[1] if len(a) > 1 else '', flush=True)

http.server.ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1]) if len(sys.argv) > 1 else 8798), Server).serve_forever()
