import json
import logging
import os
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("little_mary")

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
UTC = timezone.utc

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_SECRET_KEY = (
    os.environ.get("SUPABASE_SECRET_KEY", "").strip()
    or os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
)
ADMIN_IDS = {
    int(x.strip())
    for x in os.environ.get("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}

LLM_API_KEY = os.environ.get("LLM_API_KEY", "").strip()
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
LLM_MODEL = os.environ.get("LLM_MODEL", "deepseek-chat").strip()

DEFAULT_APP_MODE = (os.environ.get("APP_MODE", "sandbox").strip().lower() or "sandbox")
if DEFAULT_APP_MODE not in ("sandbox", "live"):
    DEFAULT_APP_MODE = "sandbox"

WEBHOOK_SECRET = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "").strip()
CRON_SECRET = os.environ.get("CRON_SECRET", "").strip()

TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"
REST_URL = f"{SUPABASE_URL}/rest/v1"
HTTP = requests.Session()


def vn_dt(value: str | datetime | date | None = None) -> datetime:
    if value is None:
        return datetime.now(VN_TZ)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(VN_TZ)
    if isinstance(value, date):
        return datetime.combine(value, time.min, VN_TZ)
    text = str(value).replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(VN_TZ)


def utc_iso(value: datetime | str | None = None) -> str:
    if value is None:
        dt = datetime.now(UTC)
    elif isinstance(value, str):
        dt = vn_dt(value).astimezone(UTC)
    else:
        dt = value.astimezone(UTC)
    return dt.isoformat()


def vn_today() -> date:
    return vn_dt().date()


def day_close_dt(day_date: date) -> datetime:
    return datetime.combine(day_date, time(23, 59), VN_TZ)


def log_event(event: str, **fields) -> None:
    payload = {"event": event, **fields}
    try:
        log.info(json.dumps(payload, ensure_ascii=False, default=str))
    except Exception:
        log.info("%s %s", event, payload)


def chunk_text(text: str, limit: int = 4000) -> list[str]:
    text = text or ""
    if len(text) <= limit:
        return [text]
    chunks, current = [], ""
    for line in text.split("\n"):
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > limit:
            if current:
                chunks.append(current)
            while len(line) > limit:
                chunks.append(line[:limit])
                line = line[limit:]
            current = line
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks or [""]


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except Exception:
        return None
