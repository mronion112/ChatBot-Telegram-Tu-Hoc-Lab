import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mary import lm2bot, lm2db, lm2http  # noqa: E402
from mary.core import CRON_SECRET, WEBHOOK_SECRET, log_event  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def _respond_raw(self, status: int, content_type: str, body: str) -> None:
        raw = (body or "").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _respond(self, status: int, payload: dict | str) -> None:
        if isinstance(payload, dict):
            self._respond_raw(status, "application/json; charset=utf-8",
                              json.dumps(payload, ensure_ascii=False, default=str))
        else:
            self._respond_raw(status, "text/plain; charset=utf-8", payload)

    def _diag(self, path: str):
        from mary import tg
        from mary.core import BOT_TOKEN

        info = {
            "request_path": path,
            "bot_token_set": bool(BOT_TOKEN),
            "bot_token_len": len(BOT_TOKEN),
            "webhook_secret_set": bool(WEBHOOK_SECRET),
            "cron_secret_set": bool(CRON_SECRET),
            "supabase_url_set": bool(os.environ.get("SUPABASE_URL", "").strip()),
            "supabase_secret_set": bool(
                (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
            ),
            "supabase_publishable_set": bool(os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()),
            "admin_ids_count": len([x for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip().isdigit()]),
            "super_admin_emails_count": len(
                [x for x in os.environ.get("SUPER_ADMIN_EMAILS", "").split(",") if x.strip()]
            ),
            "google_spreadsheet_id_set": bool(os.environ.get("GOOGLE_SPREADSHEET_ID", "").strip()),
            "google_service_json_set": bool(os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()),
            "get_me": tg.tg_call("getMe", {}),
            "webhook": tg.tg_call("getWebhookInfo", {}),
        }
        raw_google = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
        google_valid = False
        if raw_google:
            try:
                gdata = json.loads(raw_google)
                google_valid = all(k in gdata for k in ("type", "client_email", "private_key"))
            except Exception:
                google_valid = False
        info["google_configured"] = bool(
            raw_google and google_valid and os.environ.get("GOOGLE_SPREADSHEET_ID", "").strip()
        )
        info["google_service_json_valid"] = google_valid
        try:
            lm2db.get_state("diag:ping")
            info["lm2_tables"] = "ok"
        except Exception as exc:
            info["lm2_tables"] = f"error: {str(exc)[:200]}"
        return info

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        kind = lm2http.classify("GET", path, query, self.headers, None)
        if kind == "diag":
            info = self._diag(path)
            if lm2http.qfirst(query, "setwebhook") in ("1", "true"):
                if not lm2http.cron_authorized(self.headers, query):
                    self._respond(401, {"ok": False, "error": "unauthorized"})
                    return
                from mary import tg
                from mary.core import WEBHOOK_SECRET as WH

                scheme = self.headers.get("X-Forwarded-Proto", "https")
                host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host", "")
                url = f"{scheme}://{host}/api/webhook"
                payload = {"url": url, "allowed_updates": ["message", "callback_query"]}
                if WH:
                    payload["secret_token"] = WH
                info["set_webhook"] = tg.tg_call("setWebhook", payload)
                info["webhook_after"] = tg.tg_call("getWebhookInfo", {})
            self._respond(200, info)
            return
        if kind == "admin":
            status, ctype, body = lm2http.handle_admin("GET", self.path, self.headers, b"")
            self._respond_raw(status, ctype, body)
            return
        if kind == "cron":
            status, payload = lm2http.handle_cron(self.headers, query, None)
            self._respond(status, payload)
            return
        self._respond(200, "Little Mary webhook is running")

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) if length else b""
        except Exception:
            raw = b""
        data = None
        if raw:
            try:
                data = json.loads(raw.decode("utf-8"))
            except Exception:
                data = None
        kind = lm2http.classify("POST", path, query, self.headers, data)
        if kind == "admin":
            status, ctype, body = lm2http.handle_admin("POST", self.path, self.headers, raw)
            self._respond_raw(status, ctype, body)
            return
        if kind == "cron":
            params = data if isinstance(data, dict) else {}
            status, payload = lm2http.handle_cron(self.headers, query, params)
            self._respond(status, payload)
            return

        if WEBHOOK_SECRET:
            token = self.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
            if not hmac.compare_digest(token, WEBHOOK_SECRET):
                log_event("webhook_secret_mismatch", secret_configured=True, header_len=len(token))
                self._respond(401, "unauthorized")
                return
        if not isinstance(data, dict):
            log_event("webhook_bad_body", body_len=len(raw))
            self._respond(200, "OK")
            return
        try:
            update_id = data.get("update_id")
            if update_id is not None:
                try:
                    if not lm2db.claim_update(int(update_id)):
                        self._respond(200, "dup")
                        return
                except Exception as exc:
                    log_event("webhook_update_dedup_error", update_id=update_id, error=str(exc))
            lm2bot.handle_update(data)
        except Exception as exc:
            log_event("webhook_error", update_id=data.get("update_id"), error=str(exc))
        self._respond(200, "OK")
