from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

FILES = {
    "SP260418-164427.txt": b"mission log\n",
    "SP260417-101010.txt": b"mission older\n",
    "SYS260417-112735.txt": b"system log\n",
}

HTML = """
<html><body>
<select id='mission'><option>SP260418-164427.txt</option></select>
<select id='system'><option>SYS260417-112735.txt</option></select>
<script>
setTimeout(() => {
  document.getElementById('mission').insertAdjacentHTML('beforeend', '<option>SP260417-101010.txt</option>');
}, 1200);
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

HTTPServer(('127.0.0.1', 8767), Handler).serve_forever()
