import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mary import daily  # noqa: E402
from mary.core import CRON_SECRET, log_event  # noqa: E402


def _authorized(headers, query) -> bool:
    if not CRON_SECRET:
        return False
    auth = headers.get("Authorization") or headers.get("authorization") or ""
    if auth == f"Bearer {CRON_SECRET}":
        return True
    return (query.get("secret") or [""])[0] == CRON_SECRET


class handler(BaseHTTPRequestHandler):
    def _respond(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _run(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if not CRON_SECRET:
            self._respond(503, {"ok": False, "error": "CRON_SECRET is not configured"})
            return
        if not _authorized(self.headers, query):
            self._respond(401, {"ok": False, "error": "unauthorized"})
            return
        try:
            result = daily.run_cron()
            self._respond(200, {"ok": True, **result})
        except Exception as exc:
            log_event("cron_error", error=str(exc))
            self._respond(500, {"ok": False, "error": str(exc)})

    def do_GET(self):
        self._run()

    def do_POST(self):
        self._run()
