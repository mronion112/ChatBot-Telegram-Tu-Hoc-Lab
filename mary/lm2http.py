"""Routing/dispatch dung chung cho webhook, cron, admin tren Vercel."""
import hmac
import json
from urllib.parse import parse_qs

from . import lm2admin, lm2cron, lm2seed
from .core import CRON_SECRET, log_event
from .lm2admin_ui import ADMIN_HTML


def qfirst(query: dict, key: str) -> str:
    if not query:
        return ""
    value = query.get(key)
    if isinstance(value, (list, tuple)):
        return str(value[0]) if value else ""
    return str(value or "")


def is_cron_bearer(headers) -> bool:
    if not CRON_SECRET:
        return False
    auth = headers.get("Authorization") or headers.get("authorization") or ""
    return hmac.compare_digest(str(auth), f"Bearer {CRON_SECRET}")


def cron_authorized(headers, query) -> bool:
    if not CRON_SECRET:
        return False
    if is_cron_bearer(headers):
        return True
    secret = qfirst(query, "secret")
    return hmac.compare_digest(secret, CRON_SECRET)


def _looks_telegram(data) -> bool:
    if not isinstance(data, dict):
        return False
    keys = ("update_id", "message", "callback_query", "edited_message", "channel_post",
            "my_chat_member", "inline_query", "chat_member")
    return any(k in data for k in keys)


def classify(method: str, path: str, query: dict, headers, data=None) -> str:
    """Tra ve: diag | admin | cron | webhook | health."""
    method = (method or "").upper()
    p = (path or "").lower().rstrip("/")
    if method == "GET" and qfirst(query, "diag") in ("1", "true"):
        return "diag"
    admin_path = "admin" in p
    cron_path = "cron" in p
    cron_q = qfirst(query, "cron") in ("1", "true") or qfirst(query, "job") == "cron"
    has_action_q = bool(qfirst(query, "action"))
    cron_bearer = is_cron_bearer(headers)
    accept = str(headers.get("Accept") or headers.get("accept") or "")
    if method == "GET":
        if admin_path or (has_action_q and not cron_path):
            return "admin"
        if cron_path or cron_q or cron_bearer:
            return "cron"
        if "text/html" in accept.lower():
            return "admin"
        return "health"
    # POST
    telegram = _looks_telegram(data)
    if admin_path:
        return "admin"
    if cron_path or cron_q:
        return "cron"
    if telegram:
        return "webhook"
    if cron_bearer:
        return "cron"
    if isinstance(data, dict) and data.get("action"):
        return "admin"
    return "webhook"


def handle_cron(headers, query: dict, body_params: dict | None = None) -> tuple[int, dict]:
    params = {k: qfirst(query, k) for k in query}
    if body_params:
        params.update(body_params)
    if not CRON_SECRET:
        return 503, {"ok": False, "error": "CRON_SECRET is not configured"}
    if not cron_authorized(headers, query):
        return 401, {"ok": False, "error": "unauthorized"}
    action = str(params.get("action") or "")
    try:
        if action == "seed_all":
            return 200, {"ok": True, "seed": lm2seed.seed_all()}
        if action == "seed_vocab":
            return 200, {"ok": True, "seed": lm2seed.seed_vocab()}
        if action == "seed_mock":
            return 200, {"ok": True, "seed": lm2seed.seed_mock()}
        result = lm2cron.run_cron()
        return 200, {"ok": True, **result}
    except Exception as exc:
        log_event("cron_error", error=str(exc))
        return 500, {"ok": False, "error": str(exc)[:400]}


def handle_admin(method: str, raw_path: str, headers, body_bytes: bytes) -> tuple[int, str, str]:
    """Tra ve (status, content_type, body_string)."""
    parse = parse_qs((raw_path or "").split("?", 1)[1]) if "?" in (raw_path or "") else {}
    params = {k: str(v[0]) for k, v in parse.items() if v}
    action = params.pop("action", "")
    if method == "GET" and not action:
        return 200, "text/html; charset=utf-8", ADMIN_HTML
    if method == "GET" and action == "config":
        return 200, "application/json; charset=utf-8", json.dumps(
            lm2admin.public_config(), ensure_ascii=False, default=str
        )
    if method == "POST":
        try:
            data = json.loads(body_bytes.decode("utf-8")) if body_bytes else {}
            if isinstance(data, dict):
                action = str(data.get("action") or action)
                params.update({k: v for k, v in data.items() if k != "action"})
        except Exception as exc:
            return 400, "application/json; charset=utf-8", json.dumps(
                {"ok": False, "error": f"bad_body: {exc}"}, ensure_ascii=False
            )
    if not action:
        return 400, "application/json; charset=utf-8", json.dumps(
            {"ok": False, "error": "missing_action"}, ensure_ascii=False
        )
    auth = headers.get("Authorization") or headers.get("authorization") or ""
    token = auth[7:].strip() if str(auth).lower().startswith("bearer ") else ""
    try:
        user = lm2admin.authenticate(token)
    except Exception as exc:
        log_event("lm2_admin_auth_exception", error=str(exc))
        user = None
    if not user:
        return 401, "application/json; charset=utf-8", json.dumps({"ok": False, "error": "unauthorized"})
    if not lm2admin.is_super_admin(user):
        return 403, "application/json; charset=utf-8", json.dumps({"ok": False, "error": "forbidden"})
    try:
        result = lm2admin.dispatch(action, params, user)
    except Exception as exc:
        log_event("lm2_admin_action_error", action=action, error=str(exc))
        return 500, "application/json; charset=utf-8", json.dumps(
            {"ok": False, "error": str(exc)[:300]}, ensure_ascii=False, default=str
        )
    status = 200 if result.get("ok") else 400
    return status, "application/json; charset=utf-8", json.dumps(result, ensure_ascii=False, default=str)
