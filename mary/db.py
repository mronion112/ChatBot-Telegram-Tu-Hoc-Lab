from datetime import datetime, timedelta, timezone

import requests

from .core import HTTP, REST_URL, SUPABASE_SECRET_KEY, log_event, utc_iso

REST_TIMEOUT = 12


def sb_headers(prefer: str | None = None) -> dict:
    headers = {
        "apikey": SUPABASE_SECRET_KEY,
        "Authorization": f"Bearer {SUPABASE_SECRET_KEY}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    return headers


def _url(table: str) -> str:
    return f"{REST_URL}/{table}"


def _check(r: requests.Response, table: str) -> None:
    if r.status_code >= 400:
        body = r.text[:600]
        hint = ""
        if r.status_code == 404 or "does not exist" in body or "PGRST205" in body:
            hint = "table missing -> chay sql/little_mary.sql tren Supabase"
        log_event("supabase_error", table=table, status=r.status_code, body=body, hint=hint)
        raise RuntimeError(f"Supabase {table} {r.status_code}: {body}")


def sb_select(table: str, params: dict) -> list[dict]:
    r = HTTP.get(_url(table), params=params, headers=sb_headers(), timeout=REST_TIMEOUT)
    _check(r, table)
    data = r.json()
    return data if isinstance(data, list) else []


def sb_select_one(table: str, params: dict) -> dict | None:
    rows = sb_select(table, {**params, "limit": "1"})
    return rows[0] if rows else None


def sb_select_all(table: str, params: dict, page_size: int = 1000, max_pages: int = 20) -> list[dict]:
    rows: list[dict] = []
    base = dict(params)
    base.pop("limit", None)
    base.pop("offset", None)
    for page in range(max_pages):
        p = {**base, "limit": str(page_size), "offset": str(page * page_size)}
        chunk = sb_select(table, p)
        rows.extend(chunk)
        if len(chunk) < page_size:
            break
    return rows


def sb_insert(table: str, row: dict | list[dict], ignore: bool = False, on_conflict: str | None = None):
    prefer = "resolution=ignore-duplicates,return=representation" if ignore else "return=representation"
    params = {"on_conflict": on_conflict} if on_conflict else None
    r = HTTP.post(
        _url(table),
        params=params,
        headers=sb_headers(prefer),
        json=row,
        timeout=REST_TIMEOUT,
    )
    if r.status_code == 409 and ignore:
        return []
    _check(r, table)
    try:
        data = r.json()
    except Exception:
        return []
    return data if isinstance(data, list) else ([data] if data else [])


def sb_upsert(
    table: str,
    row: dict | list[dict],
    on_conflict: str,
    ignore: bool = False,
):
    resolution = "ignore-duplicates" if ignore else "merge-duplicates"
    r = HTTP.post(
        _url(table),
        params={"on_conflict": on_conflict},
        headers=sb_headers(f"resolution={resolution},return=representation"),
        json=row,
        timeout=REST_TIMEOUT,
    )
    if r.status_code == 409 and ignore:
        return []
    _check(r, table)
    try:
        data = r.json()
    except Exception:
        return []
    return data if isinstance(data, list) else ([data] if data else [])


def sb_patch(table: str, params: dict, patch: dict) -> None:
    r = HTTP.patch(_url(table), params=params, headers=sb_headers("return=minimal"), json=patch, timeout=REST_TIMEOUT)
    _check(r, table)


def sb_delete(table: str, params: dict) -> None:
    r = HTTP.delete(_url(table), params=params, headers=sb_headers("return=minimal"), timeout=REST_TIMEOUT)
    _check(r, table)


def claim_update(update_id) -> bool:
    if update_id is None:
        return True
    rows = sb_insert("mary_updates", {"update_id": int(update_id)}, ignore=True, on_conflict="update_id")
    return bool(rows)


def claim_job(job_key: str) -> bool:
    rows = sb_insert("mary_job_runs", {"job_key": job_key}, ignore=True, on_conflict="job_key")
    return bool(rows)


def claim_lock(lock_key: str, ttl_seconds: int = 600) -> bool:
    rows = sb_insert("mary_locks", {"lock_key": lock_key}, ignore=True, on_conflict="lock_key")
    if rows:
        return True
    existing = sb_select_one("mary_locks", {"lock_key": f"eq.{lock_key}", "select": "created_at"})
    if not existing:
        return False
    try:
        created = datetime.fromisoformat(existing["created_at"].replace("Z", "+00:00"))
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - created > timedelta(seconds=ttl_seconds):
            sb_delete("mary_locks", {"lock_key": f"eq.{lock_key}"})
            rows = sb_insert("mary_locks", {"lock_key": lock_key}, ignore=True, on_conflict="lock_key")
            return bool(rows)
    except Exception:
        pass
    return False


def release_lock(lock_key: str) -> None:
    try:
        sb_delete("mary_locks", {"lock_key": f"eq.{lock_key}"})
    except Exception as exc:
        log_event("release_lock_error", key=lock_key, error=str(exc))


def get_state(key: str, default=None):
    row = sb_select_one("mary_bot_state", {"key": f"eq.{key}"})
    if not row:
        return default
    return row.get("value", default)


def set_state(key: str, value) -> None:
    sb_upsert(
        "mary_bot_state",
        {"key": key, "value": value, "updated_at": utc_iso()},
        "key",
    )
