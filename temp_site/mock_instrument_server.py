from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

FILES = {
    "SP260418-164427.txt": b"mission log\n",
    "SYS260417-112735.txt": b"system log\n",
}

HTML = """
<html><body>
<h2>MISSION LOG</h2>
<select><option>SP260418-164427.txt</option></select>
<h2>SYSTEM LOG</h2>
<select><option>SYS260417-112735.txt</option></select>
</body></html>
"""

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(HTML.encode("utf-8"))
            return

        if parsed.path == "/downloadLog":
            params = parse_qs(parsed.query)
            name = params.get("file", [""])[0]
            data = FILES.get(name)
            if data is None:
                self.send_response(404)
                self.end_headers()
                return

            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.end_headers()
            self.wfile.write(data)
            return

        self.send_response(404)
        self.end_headers()

HTTPServer(("127.0.0.1", 8766), Handler).serve_forever()
