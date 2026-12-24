import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mary import lm2admin  # noqa: E402
from mary.core import log_event  # noqa: E402
from mary.lm2admin_ui import ADMIN_HTML  # noqa: E402


def _bearer(headers) -> str:
    auth = headers.get("Authorization") or headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


class handler(BaseHTTPRequestHandler):
    def _html(self, status: int, html: str) -> None:
        raw = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _dispatch(self, action: str, params: dict, headers) -> None:
        token = _bearer(headers)
        try:
            user = lm2admin.authenticate(token)
        except Exception as exc:
            log_event("lm2_admin_auth_exception", error=str(exc))
            user = None
        if not user:
            self._json(401, {"ok": False, "error": "unauthorized"})
            return
        if not lm2admin.is_super_admin(user):
            self._json(403, {"ok": False, "error": "forbidden"})
            return
        try:
            result = lm2admin.dispatch(action, params, user)
        except Exception as exc:
            log_event("lm2_admin_action_error", action=action, error=str(exc))
            self._json(500, {"ok": False, "error": str(exc)[:300]})
            return
        self._json(200 if result.get("ok") else 400, result)

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        params = {k: v[0] for k, v in query.items() if v}
        action = params.pop("action", "")
        if not action:
            self._html(200, ADMIN_HTML)
            return
        if action == "config":
            self._json(200, lm2admin.public_config())
            return
        self._dispatch(action, params, self.headers)

    def do_POST(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        params = {k: v[0] for k, v in query.items() if v}
        action = params.pop("action", "")
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length) if length else b""
            data = json.loads(body.decode("utf-8")) if body else {}
            if isinstance(data, dict):
                action = str(data.get("action") or action)
                merged = {k: v for k, v in data.items() if k != "action"}
                params.update(merged)
        except Exception as exc:
            self._json(400, {"ok": False, "error": f"bad_body: {exc}"})
            return
        if not action:
            self._json(400, {"ok": False, "error": "missing_action"})
            return
        self._dispatch(action, params, self.headers)
