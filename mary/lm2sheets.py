"""Google Sheets integration + outbox worker (Supabase la source of truth)."""
import json
import os
import time
from datetime import timedelta
from urllib.parse import quote

from . import content, lm2db, lm2report
from .core import HTTP, log_event, utc_iso, vn_dt
from .db import sb_patch, sb_select, sb_select_all
from .lm2scoring import completion_rate

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
SPREADSHEET_ID = os.environ.get("GOOGLE_SPREADSHEET_ID", "").strip()
SERVICE_ACCOUNT_JSON = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()

_creds = None

CLASS_WIDTHS = [90, 170, 120, 120, 80, 70, 50, 170, 250, 250, 250, 95, 140, 140, 80, 90, 90, 220, 280, 130, 220]
CLASS_WRAP_COLS = [(8, 11), (18, 19)]
CLASS_CENTER_COLS = [0, 4, 6, 11, 13, 14, 15, 16]
REGISTER_WIDTHS = [150, 170, 170, 130, 130, 180, 180, 80, 170, 90, 170, 200]
REGISTER_WRAP_COLS = [(2, 4), (5, 7), (8, 9), (10, 11)]


def is_configured() -> bool:
    return bool(SPREADSHEET_ID and SERVICE_ACCOUNT_JSON)


def _token() -> str:
    global _creds
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    if _creds is None:
        info = json.loads(SERVICE_ACCOUNT_JSON)
        _creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    if not _creds.valid:
        _creds.refresh(Request())
    return _creds.token


def _api(method: str, path: str, params: dict | None = None, body: dict | None = None) -> dict:
    if not is_configured():
        raise RuntimeError("GOOGLE_SHEETS_NOT_CONFIGURED")
    url = f"https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}{path}"
    r = HTTP.request(
        method,
        url,
        params=params,
        json=body,
        headers={"Authorization": f"Bearer {_token()}", "Content-Type": "application/json"},
        timeout=20,
    )
    if r.status_code >= 400:
        raise RuntimeError(f"Google Sheets {r.status_code}: {r.text[:400]}")
    if not r.text:
        return {}
    try:
        return r.json()
    except Exception:
        return {}


def _color(hexstr: str) -> dict:
    h = hexstr.lstrip("#")
    return {
        "red": int(h[0:2], 16) / 255.0,
        "green": int(h[2:4], 16) / 255.0,
        "blue": int(h[4:6], 16) / 255.0,
    }


def _range(sheet_name: str, a1: str) -> str:
    escaped = sheet_name.replace("'", "''")
    return f"'{escaped}'!{a1}"


def _col_letter(n: int) -> str:
    n = max(1, int(n))
    out = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out


def get_meta() -> dict:
    return _api("GET", "")


def sheet_map() -> dict[str, int]:
    meta = get_meta()
    result = {}
    for sh in meta.get("sheets", []):
        props = sh.get("properties", {})
        result[props.get("title", "")] = int(props.get("sheetId", 0))
    return result


def get_values(sheet_name: str, a1: str) -> list[list]:
    data = _api("GET", f"/values/{quote(_range(sheet_name, a1), safe='')}", params={"valueRenderOption": "UNFORMATTED_VALUE"})
    return data.get("values") or []


def update_values(sheet_name: str, a1: str, rows: list[list]) -> None:
    _api(
        "PUT",
        f"/values/{quote(_range(sheet_name, a1), safe='')}",
        params={"valueInputOption": "RAW"},
        body={"values": rows},
    )


def append_values(sheet_name: str, rows: list[list]) -> None:
    _api(
        "POST",
        f"/values/{quote(_range(sheet_name, 'A1'), safe='')}:append",
        params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
        body={"values": rows},
    )


def batch_values_update(data: list[dict]) -> None:
    _api("POST", "/values:batchUpdate", body={"valueInputOption": "RAW", "data": data})


def clear_values(sheet_name: str, a1: str) -> None:
    _api("POST", f"/values/{quote(_range(sheet_name, a1), safe='')}:clear", body={})


def batch_update(requests: list[dict]) -> dict:
    return _api("POST", ":batchUpdate", body={"requests": requests})


def _header_format(bg="#DCEAF3", fg="#1F4E6B") -> dict:
    return {
        "backgroundColor": _color(bg),
        "textFormat": {"foregroundColor": _color(fg), "bold": True, "fontFamily": "Roboto", "fontSize": 10},
        "horizontalAlignment": "CENTER",
        "verticalAlignment": "MIDDLE",
        "wrapStrategy": "WRAP",
    }


def _table_design_requests(sheet_id: int, col_count: int, widths: list[int],
                           wrap_cols: list[tuple[int, int]], center_cols: list[int],
                           with_filter: bool = True) -> list[dict]:
    requests: list[dict] = []
    requests.append({
        "updateSheetProperties": {
            "properties": {
                "sheetId": sheet_id,
                "gridProperties": {"rowCount": 1000, "columnCount": col_count, "frozenRowCount": 1},
            },
            "fields": "gridProperties",
        }
    })
    requests.append({
        "repeatCell": {
            "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1,
                      "startColumnIndex": 0, "endColumnIndex": col_count},
            "cell": {"userEnteredFormat": _header_format()},
            "fields": "userEnteredFormat",
        }
    })
    for i, width in enumerate(widths[:col_count]):
        requests.append({
            "updateDimensionProperties": {
                "range": {"sheetId": sheet_id, "dimension": "COLUMNS", "startIndex": i, "endIndex": i + 1},
                "properties": {"pixelSize": width},
                "fields": "pixelSize",
            }
        })
    for start, end in wrap_cols:
        requests.append({
            "repeatCell": {
                "range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": 1000,
                          "startColumnIndex": start, "endColumnIndex": end},
                "cell": {"userEnteredFormat": {"wrapStrategy": "WRAP", "verticalAlignment": "TOP"}},
                "fields": "userEnteredFormat(wrapStrategy,verticalAlignment)",
            }
        })
    for col in center_cols:
        requests.append({
            "repeatCell": {
                "range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": 1000,
                          "startColumnIndex": col, "endColumnIndex": col + 1},
                "cell": {"userEnteredFormat": {"horizontalAlignment": "CENTER"}},
                "fields": "userEnteredFormat.horizontalAlignment",
            }
        })
    requests.append({
        "addBanding": {
            "bandedRange": {
                "range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": 1000,
                          "startColumnIndex": 0, "endColumnIndex": col_count},
                "rowProperties": {
                    "firstBandColor": _color("#FFFFFF"),
                    "secondBandColor": _color("#F3F8FC"),
                },
            }
        }
    })
    if with_filter:
        requests.append({
            "setBasicFilter": {
                "filter": {
                    "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1000,
                              "startColumnIndex": 0, "endColumnIndex": col_count}
                }
            }
        })
    return requests


def _status_conditional_requests(sheet_id: int, status_col: int) -> list[dict]:
    rules = [
        ("Hoàn thành", "#E3F4E4", "#1E6B36"),
        ("Nghỉ có xác nhận", "#FFF4D6", "#7A5B00"),
        ("Chưa phản hồi", "#EEEEEE", "#555555"),
    ]
    requests = []
    for text, bg, fg in rules:
        rule = {
            "ranges": [{"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": 1000,
                        "startColumnIndex": status_col, "endColumnIndex": status_col + 1}],
            "booleanRule": {
                "condition": {"type": "TEXT_EQ", "values": [{"userEnteredValue": text}]},
                "format": {"backgroundColor": _color(bg), "textFormat": {"foregroundColor": _color(fg)}},
            },
        }
        requests.append({"addConditionalFormatRule": {"rule": rule, "index": 0}})
    return requests


def _class_design(sheet_id: int) -> None:
    requests = _table_design_requests(sheet_id, 21, CLASS_WIDTHS, CLASS_WRAP_COLS, CLASS_CENTER_COLS)
    requests.extend(_status_conditional_requests(sheet_id, 12))
    batch_update(requests)


def _register_design(sheet_id: int) -> None:
    batch_update(_table_design_requests(sheet_id, 12, REGISTER_WIDTHS, REGISTER_WRAP_COLS, [3, 7, 9]))


def _dashboard_design(sheet_id: int) -> None:
    widths = [210, 160, 130, 110, 110, 120]
    requests = [
        {"updateSheetProperties": {
            "properties": {"sheetId": sheet_id, "gridProperties": {"rowCount": 1000, "columnCount": 6}},
            "fields": "gridProperties",
        }},
        {"repeatCell": {
            "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 6},
            "cell": {"userEnteredFormat": {"textFormat": {"foregroundColor": _color("#1F4E6B"), "bold": True, "fontSize": 13}}},
            "fields": "userEnteredFormat",
        }},
        {"repeatCell": {
            "range": {"sheetId": sheet_id, "startRowIndex": 3, "endRowIndex": 4, "startColumnIndex": 0, "endColumnIndex": 6},
            "cell": {"userEnteredFormat": _header_format()},
            "fields": "userEnteredFormat",
        }},
    ]
    for i, width in enumerate(widths):
        requests.append({
            "updateDimensionProperties": {
                "range": {"sheetId": sheet_id, "dimension": "COLUMNS", "startIndex": i, "endIndex": i + 1},
                "properties": {"pixelSize": width},
                "fields": "pixelSize",
            }
        })
    batch_update(requests)


def ensure_class_sheet(class_row: dict) -> None:
    """Tao tab neu thieu, ghi header neu trong, format 1 lan duy nhat."""
    class_id = int(class_row["id"])
    sheet_name = class_row["sheet_name"]
    tabs = sheet_map()
    should_design = False
    sheet_id = tabs.get(sheet_name)
    if sheet_id is None:
        col = 21
        resp = batch_update([{
            "addSheet": {
                "properties": {
                    "title": sheet_name,
                    "gridProperties": {"rowCount": 1000, "columnCount": col, "frozenRowCount": 1},
                }
            }
        }])
        replies = resp.get("replies") or []
        sheet_id = int(replies[0]["addSheet"]["properties"]["sheetId"]) if replies else 0
        update_values(sheet_name, "A1:U1", [lm2report.CLASS_SHEET_HEADERS])
        should_design = not class_row.get("sheet_design_applied")
    else:
        existing = get_values(sheet_name, "A1:U1")
        first = existing[0] if existing else []
        if not any(str(c or "").strip() for c in first):
            update_values(sheet_name, "A1:U1", [lm2report.CLASS_SHEET_HEADERS])
            should_design = not class_row.get("sheet_design_applied")
        elif [str(c or "") for c in first[:len(lm2report.CLASS_SHEET_HEADERS)]] == lm2report.CLASS_SHEET_HEADERS:
            should_design = not class_row.get("sheet_design_applied")
    if should_design:
        _class_design(sheet_id)
        sb_patch("lm2_classes", {"id": f"eq.{class_id}"}, {"sheet_design_applied": True, "sheet_sync_status": "ready"})
    else:
        sb_patch("lm2_classes", {"id": f"eq.{class_id}"}, {"sheet_sync_status": "ready"})


def ensure_register_log() -> None:
    tabs = sheet_map()
    sheet_id = tabs.get("Register Log")
    created_or_empty = False
    if sheet_id is None:
        resp = batch_update([{
            "addSheet": {
                "properties": {
                    "title": "Register Log",
                    "gridProperties": {"rowCount": 1000, "columnCount": 12, "frozenRowCount": 1},
                }
            }
        }])
        replies = resp.get("replies") or []
        sheet_id = int(replies[0]["addSheet"]["properties"]["sheetId"]) if replies else 0
        update_values("Register Log", "A1:L1", [lm2report.REGISTER_LOG_HEADERS])
        created_or_empty = True
    else:
        existing = get_values("Register Log", "A1:L1")
        if not existing or not any(str(c or "").strip() for c in existing[0]):
            update_values("Register Log", "A1:L1", [lm2report.REGISTER_LOG_HEADERS])
            created_or_empty = True
    if created_or_empty:
        _register_design(sheet_id)


def ensure_dashboard() -> None:
    tabs = sheet_map()
    if "Dashboard" not in tabs:
        resp = batch_update([{
            "addSheet": {
                "properties": {
                    "title": "Dashboard",
                    "gridProperties": {"rowCount": 1000, "columnCount": 6},
                }
            }
        }])
        replies = resp.get("replies") or []
        sheet_id = int(replies[0]["addSheet"]["properties"]["sheetId"]) if replies else 0
        _dashboard_design(sheet_id)
        lm2db.set_state("sheet:dashboard_ready", True)


def daily_sync(class_row: dict, records: list[tuple[str, list]]) -> None:
    sheet_name = class_row["sheet_name"]
    key_rows = get_values(sheet_name, "U:U")
    key_to_row: dict[str, int] = {}
    for idx, row in enumerate(key_rows, 1):
        if row and str(row[0] or "").strip():
            key_to_row[str(row[0]).strip()] = idx
    updates = []
    new_rows = []
    for record_key, values in records:
        row_no = key_to_row.get(record_key)
        if row_no and row_no >= 2:
            updates.append({
                "range": _range(sheet_name, f"A{row_no}:U{row_no}"),
                "values": [values],
            })
        else:
            new_rows.append(values)
    if updates:
        batch_values_update(updates)
    if new_rows:
        append_values(sheet_name, new_rows)


def register_log_append(records: list[tuple[str, list]]) -> None:
    key_rows = get_values("Register Log", "L:L")
    existing = {str(r[0]).strip() for r in key_rows if r and str(r[0] or "").strip()}
    new_rows = []
    for record_key, values in records:
        if record_key in existing:
            continue
        new_rows.append(values)
        existing.add(record_key)
    if new_rows:
        append_values("Register Log", new_rows)


def _build_daily_batch(class_id: int, entries: list[dict]) -> tuple[list, list]:
    payloads = [(row, row.get("payload") or {}) for row in entries]
    dates = sorted({str(p.get("local_date"))[:10] for _, p in payloads})
    uids = sorted({int(p["user_id"]) for _, p in payloads})
    date_in = ",".join(dates)
    uid_in = ",".join(str(u) for u in uids)
    assignments = sb_select_all(
        "lm2_daily_assignments",
        {"class_id": f"eq.{class_id}", "local_date": f"in.({date_in})"},
    )
    asg_map = {(int(a["user_id"]), str(a["local_date"])[:10]): a for a in assignments}
    statuses = sb_select_all(
        "lm2_daily_status",
        {"class_id": f"eq.{class_id}", "local_date": f"in.({date_in})"},
    )
    st_map = {(int(s["user_id"]), str(s["local_date"])[:10]): s for s in statuses}
    aid_list = ",".join(str(int(a["id"])) for a in assignments)
    comp_map: dict[int, set[str]] = {}
    if aid_list:
        comps = sb_select_all("lm2_task_completions", {"assignment_id": f"in.({aid_list})"})
        for c in comps:
            comp_map.setdefault(int(c["assignment_id"]), set()).add(str(c["task_id"]))
    students = lm2db.students_by_ids(uids)
    streaks = lm2db.streak_by_users(uids)
    vocab_rows = sb_select_all(
        "lm2_student_vocab",
        {"user_id": f"in.({uid_in})", "local_date": f"in.({date_in})"},
    )
    vocab_map: dict[tuple[int, str], list] = {}
    for v in vocab_rows:
        vocab_map.setdefault((int(v["user_id"]), str(v["local_date"])[:10]), []).append(v)
    notes_rows = sb_select_all("lm2_notes", {"local_date": f"in.({date_in})"})
    uid_set = set(uids)
    notes_map: dict[tuple[int, str], list] = {}
    for n in notes_rows:
        uid = int(n["user_id"])
        if uid not in uid_set:
            continue
        notes_map.setdefault((uid, str(n["local_date"])[:10]), []).append(n)
    now = vn_dt()
    results = []
    failures = []
    for row, payload in payloads:
        uid = int(payload["user_id"])
        date_str = str(payload["local_date"])[:10]
        key = (uid, date_str)
        assignment = asg_map.get(key)
        student = students.get(uid)
        if not assignment or not student:
            failures.append((row, f"missing assignment/student {uid} {date_str}"))
            continue
        values = lm2report.daily_sheet_row(
            assignment, st_map.get(key), comp_map.get(int(assignment["id"]), set()),
            student, streaks.get(uid) or {}, vocab_map.get(key, []), notes_map.get(key, []), now,
        )
        results.append((row, str(values[-1]), values))
    return results, failures


def process_outbox(limit: int = 150, deadline_monotonic: float | None = None) -> dict:
    if not is_configured():
        return {"skipped": True, "reason": "google_not_configured"}
    if not lm2db.claim_lock("lm2:sheet_worker", ttl_seconds=240):
        return {"locked": True}
    processed = 0
    errors = 0
    try:
        ensure_register_log()
        ensure_dashboard()
        rows = sb_select(
            "lm2_sheet_outbox",
            {
                "status": "eq.pending",
                "next_attempt_at": f"lte.{utc_iso()}",
                "order": "id.asc",
                "limit": str(limit),
            },
        )
        daily_groups: dict[int, list[dict]] = {}
        register_records: list[tuple[str, list]] = []
        register_rows: list[dict] = []
        for row in rows:
            if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
                break
            record_key = row["record_key"]
            kind = row["kind"]
            payload = row.get("payload") or {}
            try:
                if kind == "class_sheet":
                    cls = lm2db.get_class(int(payload["class_id"]))
                    if not cls:
                        raise RuntimeError("class_not_found")
                    ensure_class_sheet(cls)
                    lm2db.mark_outbox_done(record_key)
                    processed += 1
                    continue
                if kind == "daily_record":
                    daily_groups.setdefault(int(payload["class_id"]), []).append(row)
                    continue
                if kind == "register_log":
                    values = payload.get("values") or []
                    if not values:
                        raise RuntimeError("empty_register_payload")
                    register_records.append((record_key, values))
                    register_rows.append(row)
                    continue
                raise RuntimeError(f"unknown_outbox_kind:{kind}")
            except Exception as exc:
                errors += 1
                attempts = int(row.get("attempts") or 0) + 1
                lm2db.mark_outbox_error(record_key, attempts, str(exc), 60)
                log_event("lm2_outbox_error", record_key=record_key, kind=kind, error=str(exc))
        for class_id, entries in daily_groups.items():
            if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
                break
            targets = entries
            cls = lm2db.get_class(class_id)
            try:
                if not cls:
                    raise RuntimeError("class_not_found")
                results, failures = _build_daily_batch(class_id, targets)
                for failed_row, err in failures:
                    errors += 1
                    attempts = int(failed_row.get("attempts") or 0) + 1
                    lm2db.mark_outbox_error(failed_row["record_key"], attempts, err, 60)
                if results:
                    daily_sync(cls, [(rk, values) for _, rk, values in results])
                    for row, _, _ in results:
                        lm2db.mark_outbox_done(row["record_key"])
                    processed += len(results)
            except Exception as exc:
                log_event("lm2_daily_sync_error", class_id=class_id, error=str(exc))
                for row in targets:
                    errors += 1
                    attempts = int(row.get("attempts") or 0) + 1
                    lm2db.mark_outbox_error(row["record_key"], attempts, str(exc), 60)
        if register_records:
            try:
                register_log_append(register_records)
                for row in register_rows:
                    lm2db.mark_outbox_done(row["record_key"])
                processed += len(register_records)
            except Exception as exc:
                log_event("lm2_register_sync_error", error=str(exc))
                for row in register_rows:
                    errors += 1
                    attempts = int(row.get("attempts") or 0) + 1
                    lm2db.mark_outbox_error(row["record_key"], attempts, str(exc), 60)
    finally:
        lm2db.release_lock("lm2:sheet_worker")
    return {"processed": processed, "errors": errors}


def compute_dashboard_payload(local_date) -> dict:
    """Tong hop so lieu deterministic tu Supabase cho Dashboard."""
    classes = [c for c in lm2db.active_classes() if not lm2db.is_demo_class(c)]
    class_rows = []
    top_rows = []
    totals = {"classes": len(classes), "students": 0, "active_today": 0, "rest_today": 0,
              "unconfirmed_today": 0}
    for cls in classes:
        students = lm2db.class_students(int(cls["id"]))
        uids = [int(s["user_id"]) for s, _ in students]
        statuses = {}
        for uid in uids:
            st = lm2db.day_status(uid, local_date)
            statuses[uid] = st
        completed = sum(1 for uid in uids if statuses[uid] and statuses[uid].get("status") == "COMPLETED")
        rest = sum(1 for uid in uids if statuses[uid] and statuses[uid].get("status") == "REST_DAY")
        unconfirmed = len(uids) - completed - rest
        totals["students"] += len(uids)
        totals["active_today"] += completed
        totals["rest_today"] += rest
        totals["unconfirmed_today"] += unconfirmed
        class_rows.append([
            cls["name"], str(len(uids)), str(completed), str(rest), str(unconfirmed),
            f"{completion_rate(completed, len(uids))}%",
        ])
        points = lm2db.class_points_totals(uids)
        streaks = lm2db.streak_by_users(uids)
        badges = lm2db.badges_by_users(uids)
        board = lm2report.class_leaderboard([s for s, _ in students], points, streaks, badges)
        for item in board[:10]:
            top_rows.append([
                item["name"], cls["name"], str(item["points"]), str(item["current_streak"]),
                str(item["longest_streak"]), ", ".join(item["badges"]),
            ])
    totals["rate_today"] = completion_rate(totals["active_today"], totals["students"])
    top_rows.sort(key=lambda r: (-int(r[2] or 0), r[0].lower()))
    top_rows = top_rows[:20]
    return lm2report.dashboard_values(vn_dt(), totals, class_rows, top_rows)


def refresh_dashboard() -> dict:
    if not is_configured():
        return {"skipped": True}
    rows = compute_dashboard_payload(vn_dt().date())
    ensure_dashboard()
    width = max(len(r) for r in rows) if rows else 1
    padded = [r + [""] * (width - len(r)) for r in rows]
    clear_values("Dashboard", "A1:F400")
    end_col = _col_letter(width)
    update_values("Dashboard", f"A1:{end_col}{len(padded)}", padded)
    return {"rows": len(padded)}
