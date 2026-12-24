import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mary import lm2cron, lm2seed  # noqa: E402
from mary.core import CRON_SECRET, log_event  # noqa: E402


def _authorized(headers, query) -> bool:
    if not CRON_SECRET:
        return False
    auth = headers.get("Authorization") or headers.get("authorization") or ""
    if hmac.compare_digest(auth, f"Bearer {CRON_SECRET}"):
        return True
    secret = (query.get("secret") or [""])[0]
    return hmac.compare_digest(secret, CRON_SECRET)


class handler(BaseHTTPRequestHandler):
    def _respond(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _run(self, extra_params: dict | None = None):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        params = {k: v[0] for k, v in query.items() if v}
        if extra_params:
            params.update(extra_params)
        if not CRON_SECRET:
            self._respond(503, {"ok": False, "error": "CRON_SECRET is not configured"})
            return
        if not _authorized(self.headers, query):
            self._respond(401, {"ok": False, "error": "unauthorized"})
            return
        action = params.get("action") or ""
        try:
            if action == "seed_all":
                self._respond(200, {"ok": True, "seed": lm2seed.seed_all()})
                return
            if action == "seed_vocab":
                self._respond(200, {"ok": True, "seed": lm2seed.seed_vocab()})
                return
            if action == "seed_mock":
                self._respond(200, {"ok": True, "seed": lm2seed.seed_mock()})
                return
            result = lm2cron.run_cron()
            self._respond(200, {"ok": True, **result})
        except Exception as exc:
            log_event("cron_error", error=str(exc))
            self._respond(500, {"ok": False, "error": str(exc)[:400]})

    def do_GET(self):
        self._run()

    def do_POST(self):
        extra = {}
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length) if length else b""
            if body:
                data = json.loads(body.decode("utf-8"))
                if isinstance(data, dict):
                    extra = data
        except Exception:
            extra = {}
        self._run(extra)
