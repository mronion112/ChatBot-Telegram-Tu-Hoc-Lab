import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mary import lm2bot, lm2cron, lm2db  # noqa: E402
from mary.core import CRON_SECRET, WEBHOOK_SECRET, log_event  # noqa: E402


def _cron_authorized(headers, query) -> bool:
    if not CRON_SECRET:
        return False
    auth = headers.get("Authorization") or headers.get("authorization") or ""
    expected = f"Bearer {CRON_SECRET}"
    if hmac.compare_digest(auth, expected):
        return True
    secret = (query.get("secret") or [""])[0]
    return hmac.compare_digest(secret, CRON_SECRET)


class handler(BaseHTTPRequestHandler):
    def _respond(self, status: int, payload: dict | str) -> None:
        body = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, default=str)
        raw = body.encode("utf-8")
        self.send_response(status)
        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8" if isinstance(payload, dict) else "text/plain; charset=utf-8",
        )
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _diag(self):
        from mary import tg
        from mary.core import BOT_TOKEN

        info = {
            "bot_token_set": bool(BOT_TOKEN),
            "bot_token_len": len(BOT_TOKEN),
            "webhook_secret_set": bool(WEBHOOK_SECRET),
            "cron_secret_set": bool(CRON_SECRET),
            "get_me": tg.tg_call("getMe", {}),
            "webhook": tg.tg_call("getWebhookInfo", {}),
        }
        try:
            lm2db.get_state("diag:ping")
            info["lm2_tables"] = "ok"
        except Exception as exc:
            info["lm2_tables"] = f"error: {str(exc)[:200]}"
        return info

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if (query.get("diag") or [""])[0] in ("1", "true"):
            info = self._diag()
            if (query.get("setwebhook") or [""])[0] in ("1", "true"):
                if not _cron_authorized(self.headers, query):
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
        if (query.get("cron") or [""])[0] in ("1", "true") or (query.get("job") or [""])[0] == "cron":
            if not _cron_authorized(self.headers, query):
                self._respond(401, {"ok": False, "error": "unauthorized"})
                return
            try:
                result = lm2cron.run_cron()
                self._respond(200, {"ok": True, **result})
            except Exception as exc:
                log_event("cron_via_webhook_error", error=str(exc))
                self._respond(500, {"ok": False, "error": str(exc)})
            return
        self._respond(200, "Little Mary webhook is running")

    def do_POST(self):
        if WEBHOOK_SECRET:
            token = self.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
            if not hmac.compare_digest(token, WEBHOOK_SECRET):
                log_event("webhook_secret_mismatch", secret_configured=True, header_len=len(token))
                self._respond(401, "unauthorized")
                return
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            update = json.loads(body.decode("utf-8"))
        except Exception as exc:
            log_event("webhook_bad_body", error=str(exc))
            self._respond(200, "OK")
            return

        try:
            update_id = update.get("update_id")
            if update_id is not None:
                try:
                    if not lm2db.claim_update(int(update_id)):
                        self._respond(200, "dup")
                        return
                except Exception as exc:
                    log_event("claim_update_error", update_id=update_id, error=str(exc))
            lm2bot.handle_update(update)
        except Exception as exc:
            log_event("webhook_error", update_id=update.get("update_id"), error=str(exc))
        self._respond(200, "OK")
