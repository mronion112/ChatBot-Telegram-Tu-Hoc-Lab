"""DB helpers cho Little Mary v2 (bang lm2_*). Tai su dung HTTP/REST cua mary.db."""
from datetime import datetime, timedelta, timezone

from . import content
from .core import ADMIN_IDS, HTTP, REST_URL, SUPABASE_SECRET_KEY, log_event, utc_iso, vn_dt
from .db import REST_TIMEOUT, sb_delete, sb_insert, sb_patch, sb_select, sb_select_all, sb_select_one, sb_upsert, sb_headers

SESSION_TTL_MINUTES = 30


def rpc(fn: str, params: dict) -> dict:
    r = HTTP.post(f"{REST_URL}/rpc/{fn}", headers=sb_headers(), json=params, timeout=REST_TIMEOUT)
    if r.status_code >= 400:
        body = r.text[:600]
        log_event("supabase_rpc_error", fn=fn, status=r.status_code, body=body)
        raise RuntimeError(f"RPC {fn} {r.status_code}: {body}")
    try:
        data = r.json()
    except Exception:
        return {}
    if isinstance(data, list):
        return data[0] if data else {}
    return data if isinstance(data, dict) else {}


# ---------- dedup / lock / job ----------

def claim_update(update_id: int) -> bool:
    rows = sb_insert("lm2_updates", {"update_id": int(update_id)}, ignore=True, on_conflict="update_id")
    return bool(rows)


def claim_job(job_key: str) -> bool:
    rows = sb_insert("lm2_job_runs", {"job_key": job_key}, ignore=True, on_conflict="job_key")
    return bool(rows)


def claim_lock(lock_key: str, ttl_seconds: int = 300) -> bool:
    rows = sb_insert("lm2_locks", {"lock_key": lock_key}, ignore=True, on_conflict="lock_key")
    if rows:
        return True
    existing = sb_select_one("lm2_locks", {"lock_key": f"eq.{lock_key}", "select": "created_at"})
    if not existing:
        return False
    try:
        created = datetime.fromisoformat(str(existing["created_at"]).replace("Z", "+00:00"))
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - created > timedelta(seconds=ttl_seconds):
            sb_delete("lm2_locks", {"lock_key": f"eq.{lock_key}"})
            rows = sb_insert("lm2_locks", {"lock_key": lock_key}, ignore=True, on_conflict="lock_key")
            return bool(rows)
    except Exception:
        pass
    return False


def release_lock(lock_key: str) -> None:
    try:
        sb_delete("lm2_locks", {"lock_key": f"eq.{lock_key}"})
    except Exception as exc:
        log_event("lm2_release_lock_error", key=lock_key, error=str(exc))


# ---------- session flow ----------

def allow_action(user_id: int, action: str, window_seconds: int = 2) -> bool:
    import time

    bucket = int(time.time() // max(1, window_seconds))
    return claim_job(f"lm2:rl:{action}:{int(user_id)}:{bucket}")


def get_session(user_id: int) -> dict | None:
    row = sb_select_one("lm2_sessions", {"user_id": f"eq.{user_id}"})
    if not row:
        return None
    try:
        updated = datetime.fromisoformat(str(row.get("updated_at")).replace("Z", "+00:00"))
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - updated > timedelta(minutes=SESSION_TTL_MINUTES):
            clear_session(user_id)
            return None
    except Exception:
        clear_session(user_id)
        return None
    return row


def set_session(user_id: int, state: str, payload: dict | None = None) -> None:
    sb_upsert(
        "lm2_sessions",
        {"user_id": user_id, "state": state, "payload": payload or {}, "updated_at": utc_iso()},
        "user_id",
    )


def clear_session(user_id: int) -> None:
    try:
        sb_delete("lm2_sessions", {"user_id": f"eq.{user_id}"})
    except Exception as exc:
        log_event("lm2_clear_session_error", user_id=user_id, error=str(exc))


# ---------- bot state ----------

def get_state(key: str, default=None):
    row = sb_select_one("lm2_bot_state", {"key": f"eq.{key}"})
    if not row:
        return default
    return row.get("value", default)


def set_state(key: str, value) -> None:
    sb_upsert("lm2_bot_state", {"key": key, "value": value, "updated_at": utc_iso()}, "key")


def demo_mode_enabled() -> bool:
    value = get_state("config:demo_mode")
    if value is None:
        return bool(content.settings().get("demo_mode", True))
    return bool(value)


def set_demo_mode(enabled: bool) -> None:
    set_state("config:demo_mode", bool(enabled))


def demo_class_id() -> int | None:
    value = get_state("demo:class_id")
    try:
        return int(value) if value is not None else None
    except Exception:
        return None


def set_demo_class_id(class_id: int) -> None:
    set_state("demo:class_id", int(class_id))


def demo_offset(user_id: int) -> int:
    if not demo_mode_enabled():
        return 0
    value = get_state(f"demo:offset:{int(user_id)}")
    try:
        return int(value or 0)
    except Exception:
        return 0


def set_demo_offset(user_id: int, offset: int) -> None:
    set_state(f"demo:offset:{int(user_id)}", int(offset))


def is_demo_class(cls: dict | None) -> bool:
    if not cls or not demo_mode_enabled():
        return False
    did = demo_class_id()
    return did is not None and int(cls.get("id") or 0) == did


def is_demo_student(user_id: int) -> bool:
    mem = approved_membership(user_id)
    if not mem:
        return False
    return is_demo_class(get_class(int(mem["class_id"])))


def close_day_unconfirmed(assignment: dict) -> bool:
    rows = sb_upsert(
        "lm2_daily_status",
        {
            "user_id": int(assignment["user_id"]),
            "local_date": str(assignment["local_date"])[:10],
            "assignment_id": int(assignment["id"]),
            "class_id": int(assignment["class_id"]),
            "cycle_id": int(assignment["cycle_id"]),
            "day_no": int(assignment["day_no"]),
            "status": "UNCONFIRMED",
            "completed_count": 0,
            "confirmed_at": None,
            "points_awarded": 0,
        },
        "user_id,local_date",
        ignore=True,
    )
    return bool(rows)


# ---------- outbox ----------

def enqueue_outbox(record_key: str, kind: str, payload: dict) -> None:
    now = utc_iso()
    sb_upsert(
        "lm2_sheet_outbox",
        {
            "record_key": record_key,
            "kind": kind,
            "payload": payload,
            "status": "pending",
            "attempts": 0,
            "last_error": None,
            "next_attempt_at": now,
            "updated_at": now,
        },
        "record_key",
    )


def enqueue_daily_record(class_id: int, user_id: int, local_date) -> None:
    from .lm2scoring import sheet_record_key

    date_str = local_date.isoformat() if hasattr(local_date, "isoformat") else str(local_date)
    enqueue_outbox(
        sheet_record_key(class_id, user_id, date_str),
        "daily_record",
        {"class_id": int(class_id), "user_id": int(user_id), "local_date": date_str},
    )


def mark_outbox_done(record_key: str) -> None:
    sb_patch(
        "lm2_sheet_outbox",
        {"record_key": f"eq.{record_key}"},
        {"status": "done", "last_error": None, "updated_at": utc_iso()},
    )


def mark_outbox_error(record_key: str, attempts: int, error_text: str, retry_seconds: int) -> None:
    delay = min(60 * (2 ** min(attempts, 6)), 3600)
    status = "failed" if attempts >= 8 else "pending"
    next_at = (datetime.now(timezone.utc) + timedelta(seconds=delay if status == "pending" else 0)).isoformat()
    sb_patch(
        "lm2_sheet_outbox",
        {"record_key": f"eq.{record_key}"},
        {
            "attempts": attempts,
            "last_error": error_text[:500],
            "status": status,
            "next_attempt_at": next_at,
            "updated_at": utc_iso(),
        },
    )


# ---------- people / classes ----------

def get_student(user_id: int) -> dict | None:
    return sb_select_one("lm2_students", {"user_id": f"eq.{user_id}"})


def students_by_ids(user_ids: list[int]) -> dict[int, dict]:
    if not user_ids:
        return {}
    ids = ",".join(str(int(x)) for x in sorted(set(user_ids)))
    rows = sb_select_all("lm2_students", {"user_id": f"in.({ids})"})
    return {int(r["user_id"]): r for r in rows}


def save_student(user_id: int, patch: dict, insert: bool = False) -> None:
    if insert:
        row = {"user_id": user_id, **patch}
        sb_upsert("lm2_students", row, "user_id")
    else:
        sb_patch("lm2_students", {"user_id": f"eq.{user_id}"}, {**patch, "updated_at": utc_iso()})


def active_membership(user_id: int) -> dict | None:
    return sb_select_one(
        "lm2_class_memberships",
        {"user_id": f"eq.{int(user_id)}", "active": "eq.true"},
    )


def approved_membership(user_id: int) -> dict | None:
    mem = active_membership(user_id)
    if mem and mem.get("approved", True):
        return mem
    return None


def pending_memberships() -> list[dict]:
    rows = sb_select_all(
        "lm2_class_memberships",
        {"active": "eq.true", "order": "id.asc"},
    )
    return [r for r in rows if not r.get("approved", True)]


def set_membership_approved(membership_id: int, approved: bool) -> None:
    sb_patch(
        "lm2_class_memberships",
        {"id": f"eq.{int(membership_id)}"},
        {"approved": bool(approved), "left_at": None if approved else utc_iso(),
         "active": True if approved else False},
    )


def get_class(class_id: int) -> dict | None:
    return sb_select_one("lm2_classes", {"id": f"eq.{int(class_id)}"})


def classes_by_ids(class_ids: list[int]) -> dict[int, dict]:
    if not class_ids:
        return {}
    ids = ",".join(str(int(x)) for x in sorted(set(class_ids)))
    rows = sb_select_all("lm2_classes", {"id": f"in.({ids})"})
    return {int(r["id"]): r for r in rows}


def active_classes() -> list[dict]:
    return sb_select_all("lm2_classes", {"active": "eq.true", "order": "id.asc"})


def teacher_row(user_id: int) -> dict | None:
    return sb_select_one("lm2_teachers", {"user_id": f"eq.{user_id}"})


def is_teacher(user_id: int) -> bool:
    row = teacher_row(user_id)
    if row is not None:
        return bool(row.get("active"))
    return int(user_id) in ADMIN_IDS


def upsert_teacher(user_id: int, display_name: str | None = None, active: bool = True, is_mock: bool = False) -> None:
    row = {"user_id": int(user_id), "active": active, "is_mock": is_mock}
    if display_name is not None:
        row["display_name"] = display_name
    existing = teacher_row(user_id)
    if existing is None:
        sb_upsert("lm2_teachers", row, "user_id")
    elif display_name is not None or not active:
        patch = {"active": active}
        if display_name is not None:
            patch["display_name"] = display_name
        sb_patch("lm2_teachers", {"user_id": f"eq.{int(user_id)}"}, patch)


def teacher_class_ids(teacher_id: int) -> list[int]:
    links = sb_select_all("lm2_teacher_classes", {"teacher_id": f"eq.{int(teacher_id)}", "select": "class_id"})
    return [int(r["class_id"]) for r in links]


def assigned_classes(teacher_id: int) -> list[dict]:
    ids = teacher_class_ids(teacher_id)
    if not ids:
        return []
    id_list = ",".join(str(x) for x in ids)
    return sb_select_all(
        "lm2_classes",
        {"id": f"in.({id_list})", "active": "eq.true", "order": "id.asc"},
    )


def is_assigned(teacher_id: int, class_id: int) -> bool:
    if class_id is None:
        return False
    row = sb_select_one(
        "lm2_teacher_classes",
        {"teacher_id": f"eq.{int(teacher_id)}", "class_id": f"eq.{int(class_id)}"},
    )
    return row is not None


def class_teachers(class_id: int) -> list[dict]:
    links = sb_select_all("lm2_teacher_classes", {"class_id": f"eq.{int(class_id)}", "select": "teacher_id"})
    if not links:
        return []
    ids = [int(r["teacher_id"]) for r in links]
    id_list = ",".join(str(x) for x in ids)
    rows = sb_select_all("lm2_teachers", {"user_id": f"in.({id_list})"})
    by_id = {int(r["user_id"]): r for r in rows}
    result = []
    for tid in ids:
        row = by_id.get(tid)
        if row is None:
            row = {"user_id": tid, "active": True, "is_mock": False, "display_name": None}
        if row.get("active"):
            result.append(row)
    return result


def class_students(class_id: int) -> list[tuple[dict, dict]]:
    memberships = sb_select_all(
        "lm2_class_memberships",
        {"class_id": f"eq.{int(class_id)}", "active": "eq.true"},
    )
    memberships = [m for m in memberships if m.get("approved", True)]
    if not memberships:
        return []
    students = students_by_ids([int(m["user_id"]) for m in memberships])
    out = []
    for m in memberships:
        s = students.get(int(m["user_id"]))
        if s and s.get("active"):
            out.append((s, m))
    out.sort(key=lambda pair: str(pair[0].get("display_name", "")).lower())
    return out


def class_student_ids(class_id: int) -> list[int]:
    return [int(s["user_id"]) for s, _ in class_students(class_id)]


def class_name_exists(name_key: str) -> bool:
    return sb_select_one("lm2_classes", {"name_key": f"eq.{name_key}"}) is not None


def add_membership(user_id: int, class_id: int, approved: bool = True) -> None:
    existing = active_membership(user_id)
    if existing is not None:
        if int(existing.get("class_id") or 0) == int(class_id):
            if approved and not existing.get("approved", True):
                sb_patch("lm2_class_memberships", {"id": f"eq.{int(existing['id'])}"}, {"approved": True})
            return
        sb_patch("lm2_class_memberships", {"id": f"eq.{int(existing['id'])}"}, {"active": False, "left_at": utc_iso()})
    sb_insert("lm2_class_memberships", {
        "class_id": int(class_id), "user_id": int(user_id), "active": True, "approved": bool(approved),
    })


def class_report_data(class_id: int, local_date) -> dict:
    """Tong hop bao cao lop cho mot ngay (deterministic tu cac bang da luu)."""
    from . import lm2report

    cls = get_class(class_id)
    if not cls:
        return {}
    d = local_date.isoformat() if hasattr(local_date, "isoformat") else str(local_date)
    report_date = vn_dt(local_date).date()
    active_pairs = class_students(class_id)
    active_uids = []
    for s, mem in active_pairs:
        joined = mem.get("joined_at")
        if joined:
            try:
                if vn_dt(joined).date() > report_date:
                    continue
            except Exception:
                pass
        active_uids.append(int(s["user_id"]))
    status_rows = sb_select_all(
        "lm2_daily_status",
        {"class_id": f"eq.{int(class_id)}", "local_date": f"eq.{d}"},
    )
    status_by_uid = {int(r["user_id"]): r for r in status_rows}
    status_any_uids: set[int] = set()
    if active_uids:
        uid_list = ",".join(str(x) for x in sorted(active_uids))
        other_status = sb_select_all(
            "lm2_daily_status",
            {"local_date": f"eq.{d}", "user_id": f"in.({uid_list})", "select": "user_id"},
        )
        status_any_uids = {int(r["user_id"]) for r in other_status}
    # Snapshot daily record thuoc lop tai thoi diem phat sinh: neu hoc vien da co
    # daily record o lop khac trong ngay, khong dem trung o bao cao lop dich.
    active_uids = [uid for uid in active_uids if uid not in status_any_uids]
    uids = sorted(set(active_uids) | set(status_by_uid.keys()))
    students = students_by_ids(uids)
    streaks = streak_by_users(uids)
    badges = badges_by_users(uids)
    all_notes = sb_select_all("lm2_notes", {"local_date": f"eq.{d}", "order": "created_at.asc"})
    notes_by_uid: dict[int, list[str]] = {}
    for n in all_notes:
        uid = int(n["user_id"])
        if uid in students:
            notes_by_uid.setdefault(uid, []).append(str(n.get("text") or ""))
    rows = []
    completed = rest = unconfirmed = 0
    for uid in uids:
        student = students.get(uid)
        if not student:
            continue
        st = status_by_uid.get(uid)
        status = (st or {}).get("status") or "UNCONFIRMED"
        if status == "COMPLETED":
            completed += 1
        elif status == "REST_DAY":
            rest += 1
        else:
            unconfirmed += 1
        streak = streaks.get(uid) or {}
        badge_names = [str(b.get("badge_name") or "") for b in (badges.get(uid) or []) if b.get("badge_name")]
        rows.append({
            "user_id": uid,
            "name": student.get("display_name") or "",
            "status": status,
            "completed_count": int((st or {}).get("completed_count") or 0) if status == "COMPLETED" else 0,
            "current_streak": int(streak.get("current_streak") or 0),
            "longest_streak": int(streak.get("longest_streak") or 0),
            "badges": badge_names,
            "notes": notes_by_uid.get(uid, []),
        })
    rows.sort(key=lambda r: r["name"].lower())
    notable = []
    for row in sorted(rows, key=lambda r: (-r["current_streak"], r["name"].lower())):
        if row["current_streak"] >= 3 or row["badges"]:
            text = f"{row['name']} — Streak {row['current_streak']} ngày"
            if row["badges"]:
                text += f" — 🏅 {', '.join(row['badges'])}"
            notable.append(text)
        if len(notable) >= 5:
            break
    sync_map = {"ready": "đã đồng bộ", "pending": "đang chờ đồng bộ", "error": "lỗi đồng bộ"}
    return {
        "class_name": cls["name"],
        "active_count": len(uids),
        "completed": completed,
        "rest": rest,
        "unconfirmed": unconfirmed,
        "rate": round(completed * 100.0 / len(uids), 1) if uids else 0.0,
        "students": rows,
        "notable_streak": notable,
        "sheet_sync_status": sync_map.get(cls.get("sheet_sync_status") or "pending", "đang chờ đồng bộ"),
    }



# ---------- cycles ----------

def open_cycle(user_id: int) -> dict | None:
    return sb_select_one(
        "lm2_cycles",
        {"user_id": f"eq.{int(user_id)}", "status": "in.(active,awaiting_next)", "order": "id.desc"},
    )


def active_cycle(user_id: int) -> dict | None:
    return sb_select_one(
        "lm2_cycles",
        {"user_id": f"eq.{int(user_id)}", "status": "eq.active", "order": "id.desc"},
    )


def cycle_by_id(cycle_id: int) -> dict | None:
    return sb_select_one("lm2_cycles", {"id": f"eq.{int(cycle_id)}"})


def patch_cycle(cycle_id: int, patch: dict) -> None:
    sb_patch("lm2_cycles", {"id": f"eq.{int(cycle_id)}"}, patch)


def list_cycles(user_id: int, limit: int = 10) -> list[dict]:
    return sb_select_all(
        "lm2_cycles",
        {"user_id": f"eq.{int(user_id)}", "order": "id.desc", "limit": str(limit)},
    )


def today_assignment(user_id: int, local_date) -> dict | None:
    d = local_date.isoformat() if hasattr(local_date, "isoformat") else str(local_date)
    return sb_select_one(
        "lm2_daily_assignments",
        {"user_id": f"eq.{int(user_id)}", "local_date": f"eq.{d}"},
    )


def create_assignment(cycle_id: int, user_id: int, class_id: int, local_date, day_no: int,
                      knot: str, snapshot: dict, content_version: int) -> dict | None:
    d = local_date.isoformat() if hasattr(local_date, "isoformat") else str(local_date)
    rows = sb_insert(
        "lm2_daily_assignments",
        {
            "cycle_id": int(cycle_id),
            "user_id": int(user_id),
            "class_id": int(class_id),
            "local_date": d,
            "day_no": int(day_no),
            "knot": knot,
            "tasks_snapshot": snapshot,
            "content_version": int(content_version),
        },
        ignore=True,
        on_conflict="user_id,local_date",
    )
    if rows:
        return rows[0]
    return today_assignment(user_id, d)


def mark_assignment_sent(assignment_id: int) -> None:
    sb_patch("lm2_daily_assignments", {"id": f"eq.{int(assignment_id)}"}, {"sent_at": utc_iso()})


def active_students() -> list[dict]:
    return sb_select_all(
        "lm2_students",
        {"active": "eq.true", "onboarding_done": "eq.true", "order": "user_id.asc"},
    )


def ensure_daily_assignment(student: dict, local_date) -> dict | None:
    uid = int(student["user_id"])
    existing = today_assignment(uid, local_date)
    if existing:
        return existing
    cycle = active_cycle(uid)
    if not cycle:
        return None
    start_d = vn_dt(cycle["start_date"]).date()
    day_no = (local_date - start_d).days + 1
    if day_no < 1 or day_no > 7:
        return None
    mem = approved_membership(uid)
    if not mem:
        return None
    snapshot = content.task_snapshot(day_no, cycle["knot"])
    return create_assignment(
        int(cycle["id"]), uid, int(mem["class_id"]), local_date, day_no, cycle["knot"],
        snapshot, content.content_version(),
    )


def assignment_by_id(assignment_id: int) -> dict | None:
    return sb_select_one("lm2_daily_assignments", {"id": f"eq.{int(assignment_id)}"})


def day_status(user_id: int, local_date) -> dict | None:
    d = local_date.isoformat() if hasattr(local_date, "isoformat") else str(local_date)
    return sb_select_one(
        "lm2_daily_status",
        {"user_id": f"eq.{int(user_id)}", "local_date": f"eq.{d}"},
    )


def statuses_between(user_id: int, start_date, end_date) -> list[dict]:
    return sb_select_all(
        "lm2_daily_status",
        {
            "user_id": f"eq.{int(user_id)}",
            "and": f"(local_date.gte.{start_date.isoformat()},local_date.lte.{end_date.isoformat()})",
            "order": "local_date.asc",
        },
    )


def cycle_statuses(cycle_id: int) -> list[dict]:
    return sb_select_all("lm2_daily_status", {"cycle_id": f"eq.{int(cycle_id)}", "order": "local_date.asc"})


def completions_for_assignment(assignment_id: int) -> list[dict]:
    return sb_select_all(
        "lm2_task_completions",
        {"assignment_id": f"eq.{int(assignment_id)}", "order": "task_id.asc"},
    )


def ticks_for_assignment(assignment_id: int) -> list[dict]:
    return sb_select_all(
        "lm2_daily_ticks",
        {"assignment_id": f"eq.{int(assignment_id)}", "order": "task_id.asc"},
    )


def toggle_tick(assignment_id: int, user_id: int, task_id: str) -> bool:
    """Tra ve True neu task dang duoc tick."""
    existing = sb_select_one(
        "lm2_daily_ticks",
        {"assignment_id": f"eq.{int(assignment_id)}", "task_id": f"eq.{task_id}"},
    )
    if existing:
        sb_delete(
            "lm2_daily_ticks",
            {"assignment_id": f"eq.{int(assignment_id)}", "task_id": f"eq.{task_id}"},
        )
        return False
    sb_insert(
        "lm2_daily_ticks",
        {"assignment_id": int(assignment_id), "user_id": int(user_id), "task_id": task_id},
        ignore=True,
        on_conflict="assignment_id,task_id",
    )
    return True


# ---------- points / streak / badges ----------

def streak_state(user_id: int) -> dict:
    row = sb_select_one("lm2_streak_state", {"user_id": f"eq.{int(user_id)}"})
    return row or {"user_id": int(user_id), "current_streak": 0, "longest_streak": 0, "last_active_date": None}


def points_total(user_id: int) -> int:
    rows = sb_select_all("lm2_points_ledger", {"user_id": f"eq.{int(user_id)}", "select": "points"})
    return sum(int(r.get("points") or 0) for r in rows)


def class_points_totals(user_ids: list[int]) -> dict[int, int]:
    if not user_ids:
        return {}
    ids = ",".join(str(int(x)) for x in sorted(set(user_ids)))
    rows = sb_select_all(
        "lm2_points_ledger",
        {"user_id": f"in.({ids})", "select": "user_id,points"},
    )
    totals = {int(uid): 0 for uid in user_ids}
    for r in rows:
        uid = int(r["user_id"])
        totals[uid] = totals.get(uid, 0) + int(r.get("points") or 0)
    return totals


def badges_for(user_id: int) -> list[dict]:
    return sb_select_all("lm2_badges", {"user_id": f"eq.{int(user_id)}", "order": "milestone_days.asc"})


def badges_by_users(user_ids: list[int]) -> dict[int, list[dict]]:
    if not user_ids:
        return {}
    ids = ",".join(str(int(x)) for x in sorted(set(user_ids)))
    rows = sb_select_all("lm2_badges", {"user_id": f"in.({ids})", "order": "milestone_days.asc"})
    out: dict[int, list[dict]] = {}
    for r in rows:
        out.setdefault(int(r["user_id"]), []).append(r)
    return out


def streak_by_users(user_ids: list[int]) -> dict[int, dict]:
    if not user_ids:
        return {}
    ids = ",".join(str(int(x)) for x in sorted(set(user_ids)))
    rows = sb_select_all("lm2_streak_state", {"user_id": f"in.({ids})"})
    return {int(r["user_id"]): r for r in rows}


def award_milestones(user_id: int, current_streak: int) -> list[dict]:
    current_streak = int(current_streak or 0)
    if current_streak <= 0:
        return []
    existing = {int(b["milestone_days"]) for b in badges_for(user_id)}
    newly: list[dict] = []
    for m in content.badge_milestones():
        days = int(m["days"])
        if days <= current_streak and days not in existing:
            rows = sb_insert(
                "lm2_badges",
                {"user_id": int(user_id), "milestone_days": days, "badge_name": m["name"]},
                ignore=True,
                on_conflict="user_id,milestone_days",
            )
            if rows:
                newly.append({"milestone_days": days, "badge_name": m["name"]})
    return newly


# ---------- notes / vocab ----------

def add_note(user_id: int, local_date, text: str, cycle_id: int | None, day_no: int | None,
             class_id: int | None, is_late: bool = False) -> dict:
    d = local_date.isoformat() if hasattr(local_date, "isoformat") else str(local_date)
    rows = sb_insert(
        "lm2_notes",
        {
            "user_id": int(user_id),
            "local_date": d,
            "cycle_id": cycle_id,
            "day_no": day_no,
            "class_id": class_id,
            "text": text,
            "is_late": is_late,
        },
    )
    return rows[0] if rows else {}


def notes_for_date(user_id: int, local_date, class_id: int | None = None) -> list[dict]:
    d = local_date.isoformat() if hasattr(local_date, "isoformat") else str(local_date)
    params = {"user_id": f"eq.{int(user_id)}", "local_date": f"eq.{d}", "order": "created_at.asc"}
    if class_id is not None:
        params["class_id"] = f"eq.{int(class_id)}"
    return sb_select_all("lm2_notes", params)


def recent_notes(user_id: int, limit: int = 10) -> list[dict]:
    return sb_select_all(
        "lm2_notes",
        {"user_id": f"eq.{int(user_id)}", "order": "created_at.desc", "limit": str(limit)},
    )


def student_vocab(user_id: int, limit: int = 50) -> list[dict]:
    return sb_select_all(
        "lm2_student_vocab",
        {"user_id": f"eq.{int(user_id)}", "order": "added_at.desc", "limit": str(limit)},
    )


def student_vocab_for_date(user_id: int, local_date) -> list[dict]:
    d = local_date.isoformat() if hasattr(local_date, "isoformat") else str(local_date)
    return sb_select_all(
        "lm2_student_vocab",
        {"user_id": f"eq.{int(user_id)}", "local_date": f"eq.{d}", "order": "added_at.asc"},
    )


def add_student_vocab(user_id: int, local_date, word: str, meaning_vi: str | None = None,
                      ipa: str | None = None, cefr: str | None = None, word_id: int | None = None,
                      pos: str | None = None, example_en: str | None = None, topic: str | None = None,
                      added_by: str = "student") -> bool:
    d = local_date.isoformat() if hasattr(local_date, "isoformat") else str(local_date)
    rows = sb_insert(
        "lm2_student_vocab",
        {
            "user_id": int(user_id),
            "word_id": word_id,
            "word_text": word,
            "meaning_vi": meaning_vi,
            "ipa": ipa,
            "cefr": cefr,
            "pos": pos,
            "example_en": example_en,
            "topic": topic,
            "added_by": added_by,
            "local_date": d,
        },
        ignore=True,
        on_conflict="user_id,word_text",
    )
    return bool(rows)


def get_student_vocab_row(user_id: int, row_id: int) -> dict | None:
    return sb_select_one(
        "lm2_student_vocab",
        {"id": f"eq.{int(row_id)}", "user_id": f"eq.{int(user_id)}"},
    )


def mark_vocab_reviewed(user_id: int, row_id: int) -> dict | None:
    row = get_student_vocab_row(user_id, row_id)
    if not row:
        return None
    sb_patch(
        "lm2_student_vocab",
        {"id": f"eq.{int(row_id)}", "user_id": f"eq.{int(user_id)}"},
        {"last_reviewed_at": utc_iso(), "review_count": int(row.get("review_count") or 0) + 1},
    )
    return row


# ---------- events / reports ----------

def insert_event(user_id: int | None, event: str, class_id: int | None = None,
                 old_class_id: int | None = None, cefr_level: str | None = None,
                 knot: str | None = None, reminder_time: str | None = None,
                 actor_id: int | None = None, meta: dict | None = None) -> dict:
    row = {
        "user_id": user_id,
        "event": event,
        "class_id": class_id,
        "old_class_id": old_class_id,
        "cefr_level": cefr_level,
        "knot": knot,
        "reminder_time": reminder_time,
        "actor_id": actor_id,
        "meta": meta or {},
    }
    rows = sb_insert("lm2_events", row)
    return rows[0] if rows else {}


def event_by_id(event_id: int) -> dict | None:
    return sb_select_one("lm2_events", {"id": f"eq.{int(event_id)}"})


def upsert_report_log(class_id: int, local_date, teacher_id: int) -> None:
    d = local_date.isoformat() if hasattr(local_date, "isoformat") else str(local_date)
    sb_upsert(
        "lm2_teacher_report_log",
        {"class_id": int(class_id), "local_date": d, "teacher_id": int(teacher_id)},
        "class_id,local_date,teacher_id",
    )


def report_already_sent(class_id: int, local_date, teacher_id: int) -> bool:
    d = local_date.isoformat() if hasattr(local_date, "isoformat") else str(local_date)
    return sb_select_one(
        "lm2_teacher_report_log",
        {"class_id": f"eq.{int(class_id)}", "local_date": f"eq.{d}", "teacher_id": f"eq.{int(teacher_id)}"},
    ) is not None
