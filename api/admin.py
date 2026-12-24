import os
import sys
from http.server import BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mary import lm2http  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def _raw(self, status: int, content_type: str, body: str) -> None:
        raw = (body or "").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        status, ctype, body = lm2http.handle_admin("GET", self.path, self.headers, b"")
        self._raw(status, ctype, body)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) if length else b""
        except Exception:
            raw = b""
        status, ctype, body = lm2http.handle_admin("POST", self.path, self.headers, raw)
        self._raw(status, ctype, body)
