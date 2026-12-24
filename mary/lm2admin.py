"""Super Admin API (website) — xac thuc Supabase Auth JWT/session phia server."""
import json
import os

from . import lm2db, lm2report, lm2scoring, lm2seed
from .core import HTTP, SUPABASE_SECRET_KEY, SUPABASE_URL, log_event, utc_iso
from .db import sb_delete, sb_insert, sb_patch, sb_select, sb_select_all, sb_select_one, sb_upsert

SUPABASE_PUBLISHABLE_KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()
SUPER_ADMIN_EMAILS = {
    x.strip().lower()
    for x in os.environ.get("SUPER_ADMIN_EMAILS", "").split(",")
    if x.strip()
}


def public_config() -> dict:
    return {
        "supabase_url": SUPABASE_URL,
        "supabase_publishable_key": SUPABASE_PUBLISHABLE_KEY,
        "backend": "little-mary-v2",
    }


def authenticate(token: str | None) -> dict | None:
    if not token or not SUPABASE_URL:
        return None
    apikey = SUPABASE_PUBLISHABLE_KEY or SUPABASE_SECRET_KEY
    if not apikey:
        return None
    try:
        r = HTTP.get(
            f"{SUPABASE_URL}/auth/v1/user",
            headers={"apikey": apikey, "Authorization": f"Bearer {token}"},
            timeout=12,
        )
    except Exception as exc:
        log_event("lm2_admin_auth_error", error=str(exc))
        return None
    if r.status_code != 200:
        return None
    try:
        data = r.json()
    except Exception:
        return None
    email = str(data.get("email") or "").strip().lower()
    if not email:
        return None
    return {"id": data.get("id"), "email": email}


def is_super_admin(user: dict) -> bool:
    email = str(user.get("email") or "").lower()
    if email in SUPER_ADMIN_EMAILS:
        return True
    row = sb_select_one("lm2_admins", {"email": f"eq.{email}", "active": "eq.true"})
    return bool(row)


def _audit(user: dict, action: str, target: str = "", details: dict | None = None) -> None:
    sb_insert(
        "lm2_admin_audit",
        {
            "admin_email": user.get("email"),
            "admin_user_id": user.get("id"),
            "action": action,
            "target": target,
            "details": details or {},
        },
    )


def _overview() -> dict:
    classes = sb_select_all("lm2_classes", {"order": "id.asc"})
    class_list = []
    for cls in classes:
        teachers = lm2db.class_teachers(int(cls["id"]))
        class_list.append({
            "id": cls["id"],
            "name": cls["name"],
            "sheet_name": cls["sheet_name"],
            "active": cls.get("active"),
            "sheet_sync_status": cls.get("sheet_sync_status"),
            "teachers": [
                {"user_id": t.get("user_id"), "display_name": t.get("display_name"), "active": t.get("active")}
                for t in teachers
            ],
        })
    teachers = sb_select_all("lm2_teachers", {"order": "user_id.asc"})
    students = sb_select_all("lm2_students", {"select": "user_id,active,is_mock"})
    outbox_pending = sb_select("lm2_sheet_outbox", {"status": "eq.pending", "select": "record_key", "limit": "1000"})
    outbox_failed = sb_select("lm2_sheet_outbox", {"status": "eq.failed", "select": "record_key", "limit": "100"})
    audit = sb_select("lm2_admin_audit", {"order": "created_at.desc", "limit": "20"})
    return {
        "ok": True,
        "counts": {
            "classes": len(classes),
            "active_classes": sum(1 for c in classes if c.get("active")),
            "teachers": len(teachers),
            "active_teachers": sum(1 for t in teachers if t.get("active")),
            "students": len(students),
            "active_students": sum(1 for s in students if s.get("active")),
            "outbox_pending": len(outbox_pending),
            "outbox_failed": len(outbox_failed),
        },
        "classes": class_list,
        "teachers": teachers,
        "audit": audit,
    }


def _list_teachers() -> dict:
    return {"ok": True, "teachers": sb_select_all("lm2_teachers", {"order": "user_id.asc"})}


def _add_teacher(user: dict, params: dict) -> dict:
    try:
        tid = int(params.get("user_id"))
    except Exception:
        return {"ok": False, "error": "invalid_user_id"}
    if tid <= 0:
        return {"ok": False, "error": "invalid_user_id"}
    display_name = (params.get("display_name") or "").strip() or None
    existing = lm2db.teacher_row(tid)
    if existing:
        patch = {"active": True}
        if display_name:
            patch["display_name"] = display_name
        sb_patch("lm2_teachers", {"user_id": f"eq.{tid}"}, patch)
    else:
        sb_upsert(
            "lm2_teachers",
            {"user_id": tid, "display_name": display_name, "active": True, "is_mock": False},
            "user_id",
        )
    _audit(user, "add_teacher", str(tid), {"display_name": display_name})
    return {"ok": True, "teacher_id": tid}


def _set_teacher_active(user: dict, params: dict) -> dict:
    try:
        tid = int(params.get("user_id"))
    except Exception:
        return {"ok": False, "error": "invalid_user_id"}
    active = bool(params.get("active"))
    row = lm2db.teacher_row(tid)
    if not row:
        return {"ok": False, "error": "teacher_not_found"}
    sb_patch("lm2_teachers", {"user_id": f"eq.{tid}"}, {"active": active, "updated_at": utc_iso()})
    _audit(user, "set_teacher_active", str(tid), {"active": active})
    return {"ok": True}


def _assign_teacher(user: dict, params: dict) -> dict:
    try:
        class_id = int(params.get("class_id"))
        tid = int(params.get("teacher_id"))
    except Exception:
        return {"ok": False, "error": "invalid_input"}
    if not lm2db.get_class(class_id):
        return {"ok": False, "error": "class_not_found"}
    if not lm2db.teacher_row(tid):
        sb_upsert("lm2_teachers", {"user_id": tid, "active": True, "is_mock": False}, "user_id")
    sb_insert(
        "lm2_teacher_classes",
        {"teacher_id": tid, "class_id": class_id},
        ignore=True, on_conflict="teacher_id,class_id",
    )
    _audit(user, "assign_teacher", f"class:{class_id}", {"teacher_id": tid})
    return {"ok": True}


def _unassign_teacher(user: dict, params: dict) -> dict:
    try:
        class_id = int(params.get("class_id"))
        tid = int(params.get("teacher_id"))
    except Exception:
        return {"ok": False, "error": "invalid_input"}
    sb_delete(
        "lm2_teacher_classes",
        {"class_id": f"eq.{class_id}", "teacher_id": f"eq.{tid}"},
    )
    _audit(user, "unassign_teacher", f"class:{class_id}", {"teacher_id": tid})
    return {"ok": True}


def _set_student_active(user: dict, params: dict) -> dict:
    try:
        uid = int(params.get("user_id"))
    except Exception:
        return {"ok": False, "error": "invalid_user_id"}
    student = lm2db.get_student(uid)
    if not student:
        return {"ok": False, "error": "student_not_found"}
    active = bool(params.get("active"))
    lm2db.save_student(uid, {"active": active})
    if not active:
        mem = lm2db.active_membership(uid)
        class_id = int(mem["class_id"]) if mem else None
        class_name = (lm2db.get_class(class_id) or {}).get("name", "") if class_id else ""
        event = lm2db.insert_event(
            uid, "DEACTIVATED", class_id=class_id,
            cefr_level=student.get("cefr_level"), knot=student.get("knot"),
            reminder_time=student.get("reminder_time"), actor_id=None,
            meta={"admin_email": user.get("email")},
        )
        if event and event.get("id"):
            values = lm2report.register_log_row(
                event, student, "", class_name, f"super_admin:{user.get('email')}"
            )
            lm2db.enqueue_outbox(
                lm2scoring.register_record_key(int(event["id"])), "register_log", {"values": values}
            )
    _audit(user, "set_student_active", str(uid), {"active": active})
    return {"ok": True}


def _class_roster(params: dict) -> dict:
    try:
        class_id = int(params.get("class_id"))
    except Exception:
        return {"ok": False, "error": "invalid_class"}
    cls = lm2db.get_class(class_id)
    if not cls:
        return {"ok": False, "error": "class_not_found"}
    pairs = lm2db.class_students(class_id)
    uids = [int(s["user_id"]) for s, _ in pairs]
    streaks = lm2db.streak_by_users(uids)
    rows = []
    for student, membership in pairs:
        uid = int(student["user_id"])
        st = streaks.get(uid) or {}
        rows.append({
            "user_id": uid,
            "display_name": student.get("display_name"),
            "username": student.get("username"),
            "cefr_level": student.get("cefr_level"),
            "knot": student.get("knot"),
            "reminder_time": student.get("reminder_time"),
            "current_streak": int(st.get("current_streak") or 0),
            "longest_streak": int(st.get("longest_streak") or 0),
            "joined_at": membership.get("joined_at"),
            "is_mock": student.get("is_mock"),
        })
    transfers = sb_select_all(
        "lm2_class_transfers",
        {"or": f"(from_class_id.eq.{class_id},to_class_id.eq.{class_id})", "order": "transferred_at.desc", "limit": "50"},
    )
    return {"ok": True, "class": {"id": cls["id"], "name": cls["name"], "sheet_name": cls["sheet_name"],
                                  "sheet_sync_status": cls.get("sheet_sync_status")},
            "students": rows, "transfers": transfers}


def _sync_status() -> dict:
    pending = sb_select("lm2_sheet_outbox", {"status": "eq.pending", "order": "id.asc", "limit": "100"})
    failed = sb_select("lm2_sheet_outbox", {"status": "eq.failed", "order": "id.asc", "limit": "100"})
    classes = sb_select_all("lm2_classes", {"select": "id,name,sheet_name,sheet_sync_status,sheet_design_applied", "order": "id.asc"})
    return {"ok": True, "pending": pending, "failed": failed, "classes": classes}


def _retry_sync(user: dict, params: dict) -> dict:
    record_key = params.get("record_key")
    patch = {"status": "pending", "attempts": 0, "last_error": None, "next_attempt_at": utc_iso(), "updated_at": utc_iso()}
    if record_key:
        sb_patch("lm2_sheet_outbox", {"record_key": f"eq.{record_key}"}, patch)
        _audit(user, "retry_sync", str(record_key), {})
    else:
        sb_patch("lm2_sheet_outbox", {"status": "eq.failed"}, patch)
        _audit(user, "retry_sync_all", "", {})
    return {"ok": True}


def _transfers() -> dict:
    rows = sb_select_all("lm2_class_transfers", {"order": "transferred_at.desc", "limit": "100"})
    uids = [int(r["user_id"]) for r in rows]
    class_ids = [int(r["from_class_id"]) for r in rows if r.get("from_class_id")] + [int(r["to_class_id"]) for r in rows]
    students = lm2db.students_by_ids(uids)
    classes = lm2db.classes_by_ids(class_ids)
    enriched = []
    for r in rows:
        s = students.get(int(r["user_id"])) or {}
        enriched.append({
            "id": r.get("id"),
            "transferred_at": r.get("transferred_at"),
            "user_id": r["user_id"],
            "display_name": s.get("display_name"),
            "from_class": (classes.get(int(r["from_class_id"])) or {}).get("name") if r.get("from_class_id") else "",
            "to_class": (classes.get(int(r["to_class_id"])) or {}).get("name") or "",
            "performed_by": r.get("performed_by"),
            "reason": r.get("reason"),
        })
    return {"ok": True, "transfers": enriched}


def _audit_list() -> dict:
    return {"ok": True, "audit": sb_select_all("lm2_admin_audit", {"order": "created_at.desc", "limit": "100"})}


def _seed_mock(user: dict) -> dict:
    try:
        result = lm2seed.seed_all()
    except Exception as exc:
        log_event("lm2_admin_seed_error", error=str(exc))
        return {"ok": False, "error": str(exc)[:300]}
    _audit(user, "seed_mock", "", {"result": result})
    return {"ok": True, "result": result}


def _admins_list(user: dict) -> dict:
    return {"ok": True, "admins": sb_select_all("lm2_admins", {"order": "id.asc"})}


def _add_admin(user: dict, params: dict) -> dict:
    email = (params.get("email") or "").strip().lower()
    if not email or "@" not in email:
        return {"ok": False, "error": "invalid_email"}
    sb_upsert("lm2_admins", {"email": email, "role": "super_admin", "active": True}, "email")
    _audit(user, "add_admin", email, {})
    return {"ok": True}


def dispatch(action: str, params: dict, user: dict) -> dict:
    if action == "overview":
        return _overview()
    if action == "teachers":
        return _list_teachers()
    if action == "add_teacher":
        return _add_teacher(user, params)
    if action == "set_teacher_active":
        return _set_teacher_active(user, params)
    if action == "set_student_active":
        return _set_student_active(user, params)
    if action == "assign_teacher":
        return _assign_teacher(user, params)
    if action == "unassign_teacher":
        return _unassign_teacher(user, params)
    if action == "roster":
        return _class_roster(params)
    if action == "sync_status":
        return _sync_status()
    if action == "retry_sync":
        return _retry_sync(user, params)
    if action == "transfers":
        return _transfers()
    if action == "audit":
        return _audit_list()
    if action == "seed_mock":
        return _seed_mock(user)
    if action == "admins":
        return _admins_list(user)
    if action == "add_admin":
        return _add_admin(user, params)
    return {"ok": False, "error": "unknown_action"}
