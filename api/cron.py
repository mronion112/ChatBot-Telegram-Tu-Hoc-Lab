import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mary import lm2http  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def _respond(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _run(self, body_bytes: bytes = b"") -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        extra = {}
        if body_bytes:
            try:
                data = json.loads(body_bytes.decode("utf-8"))
                if isinstance(data, dict):
                    extra = data
            except Exception:
                extra = {}
        status, payload = lm2http.handle_cron(self.headers, query, extra)
        self._respond(status, payload)

    def do_GET(self):
        self._run()

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) if length else b""
        except Exception:
            raw = b""
        self._run(raw)
