from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse
import json

FILES = {
    "SP260418-164427.txt": b"mission log\n",
    "SP260417-101010.txt": b"mission older\n",
    "SYS260417-112735.txt": b"system log\n",
}

HTML = """
<html><body>
<select id='mission'></select>
<select id='system'></select>
<script>
fetch('/api/logs').then(r => r.json()).then(data => {
  for (const name of data) {
    const selectId = name.startsWith('SYS') ? 'system' : 'mission';
    const opt = document.createElement('option');
    opt.textContent = name;
    opt.value = name;
    document.getElementById(selectId).appendChild(opt);
  }
});
</script>
</body></html>
"""

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == '/':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            self.wfile.write(HTML.encode('utf-8'))
            return
        if parsed.path == '/api/logs':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(list(FILES.keys())).encode('utf-8'))
            return
        if parsed.path == '/downloadLog':
            params = parse_qs(parsed.query)
            name = params.get('file', [''])[0]
            data = FILES.get(name)
            if data is None:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.send_header('Content-Disposition', f'attachment; filename="{name}"')
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_response(404)
        self.end_headers()

HTTPServer(('127.0.0.1', 8768), Handler).serve_forever()
