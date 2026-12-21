import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mary import bot, daily, db  # noqa: E402
from mary.core import WEBHOOK_SECRET, log_event  # noqa: E402


def _cron_authorized(headers, query) -> bool:
    from mary.core import CRON_SECRET

    if not CRON_SECRET:
        return False
    auth = headers.get("Authorization") or headers.get("authorization") or ""
    if auth == f"Bearer {CRON_SECRET}":
        return True
    return (query.get("secret") or [""])[0] == CRON_SECRET


class handler(BaseHTTPRequestHandler):
    def _respond(self, status: int, payload: dict | str) -> None:
        body = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        raw = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8" if isinstance(payload, dict) else "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if (query.get("diag") or [""])[0] in ("1", "true"):
            from mary import tg
            from mary.core import BOT_TOKEN, WEBHOOK_SECRET
            info = {
                "bot_token_set": bool(BOT_TOKEN),
                "bot_token_len": len(BOT_TOKEN),
                "webhook_secret_set": bool(WEBHOOK_SECRET),
                "get_me": tg.tg_call("getMe", {}),
                "webhook": tg.tg_call("getWebhookInfo", {}),
            }
            if (query.get("setwebhook") or [""])[0] in ("1", "true"):
                if not _cron_authorized(self.headers, query):
                    self._respond(401, {"ok": False, "error": "unauthorized"})
                    return
                scheme = self.headers.get("X-Forwarded-Proto", "https")
                host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host", "")
                url = f"{scheme}://{host}/api/webhook"
                payload = {"url": url, "allowed_updates": ["message", "callback_query"]}
                if WEBHOOK_SECRET:
                    payload["secret_token"] = WEBHOOK_SECRET
                info["set_webhook"] = tg.tg_call("setWebhook", payload)
                info["webhook_after"] = tg.tg_call("getWebhookInfo", {})
            self._respond(200, info)
            return
        if (query.get("cron") or [""])[0] in ("1", "true") or (query.get("job") or [""])[0] == "cron":
            if not _cron_authorized(self.headers, query):
                self._respond(401, {"ok": False, "error": "unauthorized"})
                return
            try:
                result = daily.run_cron()
                self._respond(200, {"ok": True, **result})
            except Exception as exc:
                log_event("cron_via_webhook_error", error=str(exc))
                self._respond(500, {"ok": False, "error": str(exc)})
            return
        self._respond(200, "Little Mary webhook is running")

    def do_POST(self):
        # Tạm thời bỏ chặn secret_token để test; bật lại bằng cách set TELEGRAM_WEBHOOK_SECRET
        # trên Vercel + setWebhook kèm secret_token rồi đổi strict=True bên dưới.
        strict = False
        if WEBHOOK_SECRET and strict:
            token = self.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
            if token != WEBHOOK_SECRET:
                log_event("webhook_secret_mismatch", secret_configured=True,
                          header_len=len(token), env_len=len(WEBHOOK_SECRET))
                self._respond(401, "unauthorized")
                return
        elif WEBHOOK_SECRET:
            log_event("webhook_secret_skipped", secret_configured=True,
                      header_present=bool(self.headers.get("X-Telegram-Bot-Api-Secret-Token")))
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
                    if not db.claim_update(update_id):
                        self._respond(200, "dup")
                        return
                except Exception as exc:
                    log_event("claim_update_error", update_id=update_id, error=str(exc))
            bot.handle_update(update)
        except Exception as exc:
            log_event("webhook_error", update_id=update.get("update_id"), error=str(exc))
        self._respond(200, "OK")
