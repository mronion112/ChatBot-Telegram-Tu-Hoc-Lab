"""Super Admin API (website) — xac thuc Supabase Auth JWT/session phia server."""
import json
import os

from . import content, lm2db, lm2report, lm2scoring, lm2seed, lm2sheets, tg
from .core import HTTP, SUPABASE_SECRET_KEY, SUPABASE_URL, log_event, utc_iso, vn_today
from .db import sb_delete, sb_insert, sb_patch, sb_select, sb_select_all, sb_select_one, sb_upsert
from .i18n import t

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
        "cefr_levels": content.cefr_levels(),
        "knots": [{"key": k, "name": content.knot_name(k)} for k in content.knot_keys()],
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


def _actor_label(user: dict) -> str:
    return f"super_admin:{user.get('email') or ''}"


def _sync_demo_if_needed(class_id: int | None) -> None:
    if not class_id:
        return
    try:
        cls = lm2db.get_class(int(class_id))
        if cls and lm2db.is_demo_class(cls):
            lm2sheets.process_outbox(limit=50)
    except Exception as exc:
        log_event("lm2_admin_demo_sync_error", class_id=class_id, error=str(exc))


def _enqueue_register_log(event: dict, student: dict | None, old_class_name: str,
                          new_class_name: str, actor_label: str, class_id: int | None = None) -> None:
    if not event or not event.get("id"):
        return
    values = lm2report.register_log_row(event, student, old_class_name, new_class_name, actor_label)
    lm2db.enqueue_outbox(
        lm2scoring.register_record_key(int(event["id"])), "register_log", {"values": values}
    )
    _sync_demo_if_needed(class_id)


def _notify_student(uid: int, key: str, **kw) -> None:
    try:
        student = lm2db.get_student(uid) or {}
        lang = student.get("lang") or "vi"
        tg.send_msg(uid, t(lang, key, **kw))
    except Exception as exc:
        log_event("lm2_admin_notify_error", user_id=uid, error=str(exc))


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
    pending_memberships = lm2db.pending_memberships()
    try:
        pending_transfers = sb_select("lm2_transfer_requests", {"status": "eq.pending", "select": "id", "limit": "500"})
    except Exception:
        pending_transfers = []
    outbox_pending = sb_select("lm2_sheet_outbox", {"status": "eq.pending", "select": "record_key", "limit": "1000"})
    outbox_failed = sb_select("lm2_sheet_outbox", {"status": "eq.failed", "select": "record_key", "limit": "100"})
    audit = sb_select("lm2_admin_audit", {"order": "created_at.desc", "limit": "20"})
    return {
        "ok": True,
        "demo_mode": lm2db.demo_mode_enabled(),
        "counts": {
            "classes": len(classes),
            "active_classes": sum(1 for c in classes if c.get("active")),
            "teachers": len(teachers),
            "active_teachers": sum(1 for t in teachers if t.get("active")),
            "students": len(students),
            "active_students": sum(1 for s in students if s.get("active")),
            "pending_students": len(pending_memberships),
            "pending_transfers": len(pending_transfers),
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


def _set_demo_mode(user: dict, params: dict) -> dict:
    raw = params.get("enabled")
    if isinstance(raw, bool):
        enabled = raw
    else:
        enabled = str(raw).strip().lower() in ("1", "true", "yes", "on")
    lm2db.set_demo_mode(enabled)
    _audit(user, "set_demo_mode", "", {"enabled": enabled})
    return {"ok": True, "demo_mode": enabled}


def _sync_now(user: dict) -> dict:
    try:
        result = lm2sheets.process_outbox(limit=200)
    except Exception as exc:
        log_event("lm2_admin_sync_error", error=str(exc))
        return {"ok": False, "error": str(exc)[:300]}
    _audit(user, "sync_now", "", result if isinstance(result, dict) else {})
    return {"ok": True, "result": result}


def _create_class(user: dict, params: dict) -> dict:
    ok, err, name, sheet_name = lm2scoring.validate_class_name(params.get("name"))
    if not ok:
        return {"ok": False, "error": f"invalid_name:{err}"}
    name_key = name.lower()
    if lm2db.class_name_exists(name_key):
        return {"ok": False, "error": "duplicate_name"}
    teacher_id = params.get("teacher_id")
    if teacher_id not in (None, "", "null"):
        try:
            teacher_id = int(teacher_id)
        except Exception:
            return {"ok": False, "error": "invalid_teacher_id"}
    else:
        teacher_id = None
    candidate = sheet_name
    suffix_no = 2
    while sb_select_one("lm2_classes", {"sheet_name": f"eq.{candidate}"}):
        suffix = f" ({suffix_no})"
        candidate = sheet_name[:max(1, 100 - len(suffix))] + suffix
        suffix_no += 1
    res = lm2db.rpc("lm2_rpc_create_class", {
        "p_teacher_id": teacher_id, "p_name": name, "p_name_key": name_key,
        "p_sheet_name": candidate,
    })
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or "create_failed"}
    class_id = int(res["class_id"])
    lm2db.enqueue_outbox(lm2scoring.class_sheet_record_key(class_id), "class_sheet", {"class_id": class_id})
    lm2db.insert_event(
        None, "CLASS_CREATED", class_id=class_id, actor_id=0,
        meta={"name": name, "sheet_name": candidate, "admin_email": user.get("email")},
    )
    _audit(user, "create_class", f"class:{class_id}", {"name": name, "sheet_name": candidate, "teacher_id": teacher_id})
    return {"ok": True, "class_id": class_id, "name": name, "sheet_name": candidate}


def _pending_view() -> dict:
    rows = lm2db.pending_memberships()
    uids = [int(r["user_id"]) for r in rows]
    class_ids = [int(r["class_id"]) for r in rows]
    students = lm2db.students_by_ids(uids)
    classes = lm2db.classes_by_ids(class_ids)
    items = []
    for r in rows:
        s = students.get(int(r["user_id"])) or {}
        c = classes.get(int(r["class_id"])) or {}
        items.append({
            "membership_id": r.get("id"),
            "user_id": r["user_id"],
            "display_name": s.get("display_name"),
            "username": s.get("username"),
            "cefr_level": s.get("cefr_level"),
            "knot": s.get("knot"),
            "reminder_time": s.get("reminder_time"),
            "joined_at": r.get("joined_at"),
            "class_id": r["class_id"],
            "class_name": c.get("name"),
        })
    return {"ok": True, "pending": items}


def _approve_membership_row(user: dict, row: dict) -> dict:
    uid = int(row["user_id"])
    class_id = int(row["class_id"])
    cls = lm2db.get_class(class_id)
    if not cls or not cls.get("active"):
        return {"ok": False, "error": "class_not_found"}
    student = lm2db.get_student(uid)
    if not student:
        return {"ok": False, "error": "student_not_found"}
    knot = student.get("knot") or content.knot_keys()[0]
    lm2db.set_membership_approved(int(row["id"]), True)
    lm2db.save_student(uid, {"onboarding_done": True, "active": True})
    if not lm2db.active_cycle(uid):
        res = lm2db.rpc("lm2_rpc_start_cycle", {
            "p_user_id": uid, "p_knot": knot, "p_start_date": vn_today().isoformat(),
        })
        if not res.get("ok") and res.get("error") != "active_cycle_exists":
            log_event("lm2_admin_start_cycle_failed", user_id=uid, result=res)
            return {"ok": False, "error": res.get("error") or "start_cycle_failed"}
    student = lm2db.get_student(uid) or student
    event = lm2db.insert_event(
        uid, "REGISTERED", class_id=class_id,
        cefr_level=student.get("cefr_level"), knot=student.get("knot"),
        reminder_time=student.get("reminder_time"), actor_id=0,
        meta={"approved_by": user.get("email")},
    )
    _enqueue_register_log(event, student, "", cls["name"], _actor_label(user), class_id=class_id)
    _notify_student(uid, "lm2.ob.approved", class_name=cls["name"])
    return {"ok": True, "user_id": uid, "class_id": class_id}


def _approve_pending(user: dict, params: dict) -> dict:
    membership_id = params.get("membership_id")
    user_id = params.get("user_id")
    rows = lm2db.pending_memberships()
    target = None
    for r in rows:
        if membership_id not in (None, "") and str(r.get("id")) == str(membership_id):
            target = r
            break
        if user_id not in (None, "") and str(r.get("user_id")) == str(user_id):
            target = r
            break
    if not target:
        return {"ok": False, "error": "pending_not_found"}
    res = _approve_membership_row(user, target)
    if not res.get("ok"):
        return res
    _audit(user, "approve_pending", str(target.get("user_id")), {"class_id": target.get("class_id")})
    return {"ok": True, "user_id": target.get("user_id"), "class_id": target.get("class_id")}


def _approve_all_pending(user: dict, params: dict) -> dict:
    rows = lm2db.pending_memberships()
    done = 0
    errors = []
    for r in rows:
        res = _approve_membership_row(user, r)
        if res.get("ok"):
            done += 1
        else:
            errors.append({"user_id": r.get("user_id"), "error": res.get("error")})
    _audit(user, "approve_all_pending", "", {"approved": done, "errors": len(errors)})
    return {"ok": True, "approved": done, "errors": errors}


def _reject_pending(user: dict, params: dict) -> dict:
    membership_id = params.get("membership_id")
    user_id = params.get("user_id")
    rows = lm2db.pending_memberships()
    target = None
    for r in rows:
        if membership_id not in (None, "") and str(r.get("id")) == str(membership_id):
            target = r
            break
        if user_id not in (None, "") and str(r.get("user_id")) == str(user_id):
            target = r
            break
    if not target:
        return {"ok": False, "error": "pending_not_found"}
    uid = int(target["user_id"])
    class_id = int(target["class_id"])
    cls = lm2db.get_class(class_id) or {}
    lm2db.set_membership_approved(int(target["id"]), False)
    lm2db.save_student(uid, {"onboarding_done": False})
    _notify_student(uid, "lm2.ob.rejected", class_name=cls.get("name") or "")
    _audit(user, "reject_pending", str(uid), {"class_id": class_id})
    return {"ok": True}


def _add_student(user: dict, params: dict) -> dict:
    try:
        uid = int(params.get("user_id"))
        class_id = int(params.get("class_id"))
    except Exception:
        return {"ok": False, "error": "invalid_input"}
    if uid <= 0:
        return {"ok": False, "error": "invalid_user_id"}
    cls = lm2db.get_class(class_id)
    if not cls or not cls.get("active"):
        return {"ok": False, "error": "class_not_found"}
    existing = lm2db.get_student(uid) or {}
    cefr = params.get("cefr_level") or existing.get("cefr_level") or content.cefr_levels()[0]
    knot = params.get("knot") or existing.get("knot") or content.knot_keys()[0]
    if cefr not in content.cefr_levels():
        return {"ok": False, "error": "invalid_cefr"}
    if knot not in content.knot_keys():
        return {"ok": False, "error": "invalid_knot"}
    reminder = params.get("reminder_time") or existing.get("reminder_time") or content.default_reminder_time()
    if lm2scoring.parse_hhmm(reminder) is None:
        return {"ok": False, "error": "invalid_reminder_time"}
    display_name = (params.get("display_name") or existing.get("display_name") or f"ID {uid}").strip()[:80]
    patch = {
        "display_name": display_name,
        "lang": "vi",
        "cefr_level": cefr,
        "knot": knot,
        "reminder_time": reminder,
        "onboarding_done": True,
        "active": True,
    }
    if existing:
        lm2db.save_student(uid, patch)
        lm2db.add_membership(uid, class_id, approved=True)
    else:
        lm2db.save_student(uid, {**patch, "username": None, "next_knot": None, "is_mock": False}, insert=True)
        lm2db.add_membership(uid, class_id, approved=True)
    if not lm2db.active_cycle(uid):
        res = lm2db.rpc("lm2_rpc_start_cycle", {
            "p_user_id": uid, "p_knot": knot, "p_start_date": vn_today().isoformat(),
        })
        if not res.get("ok") and res.get("error") != "active_cycle_exists":
            log_event("lm2_admin_add_student_cycle_failed", user_id=uid, result=res)
            return {"ok": False, "error": res.get("error") or "start_cycle_failed"}
    student = lm2db.get_student(uid) or {}
    event = lm2db.insert_event(
        uid, "REGISTERED", class_id=class_id,
        cefr_level=student.get("cefr_level"), knot=student.get("knot"),
        reminder_time=student.get("reminder_time"), actor_id=0,
        meta={"added_by": user.get("email")},
    )
    _enqueue_register_log(event, student, "", cls["name"], _actor_label(user), class_id=class_id)
    _notify_student(uid, "lm2.ob.approved", class_name=cls["name"])
    _audit(user, "add_student", str(uid), {"class_id": class_id, "display_name": display_name})
    return {"ok": True, "user_id": uid, "class_id": class_id}


def _change_class_impl(user: dict, uid: int, to_class_id: int, reason: str | None,
                       action: str) -> dict:
    student = lm2db.get_student(uid)
    if not student or not student.get("active"):
        return {"ok": False, "error": "student_not_found"}
    mem = lm2db.approved_membership(uid)
    if not mem:
        return {"ok": False, "error": "no_active_class"}
    to_cls = lm2db.get_class(to_class_id)
    if not to_cls or not to_cls.get("active"):
        return {"ok": False, "error": "class_not_found"}
    if int(mem["class_id"]) == int(to_class_id):
        return {"ok": False, "error": "same_class"}
    res = lm2db.rpc("lm2_rpc_transfer_student", {
        "p_actor": 0, "p_user_id": uid, "p_to_class": to_class_id,
        "p_reason": (reason or "")[:500] or None,
    })
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or "transfer_failed"}
    event = lm2db.event_by_id(int(res["event_id"])) if res.get("event_id") else None
    student = lm2db.get_student(uid) or student
    _enqueue_register_log(
        event, student, res.get("from_name") or "", res.get("to_name") or "",
        _actor_label(user), class_id=to_class_id,
    )
    _audit(user, action, str(uid), {"from_class_id": res.get("from_class_id"),
                                    "to_class_id": to_class_id, "reason": reason or ""})
    return {"ok": True, "user_id": uid, "from_class": res.get("from_name"),
            "to_class": res.get("to_name"), "to_class_id": to_class_id}


def _change_student_class(user: dict, params: dict) -> dict:
    try:
        uid = int(params.get("user_id"))
        to_class_id = int(params.get("to_class_id"))
    except Exception:
        return {"ok": False, "error": "invalid_input"}
    return _change_class_impl(user, uid, to_class_id, params.get("reason"), "change_student_class")


def _transfer_requests() -> dict:
    try:
        rows = sb_select_all("lm2_transfer_requests", {"order": "created_at.desc", "limit": "100"})
    except Exception:
        return {"ok": True, "requests": [], "needs_sql": True}
    uids = [int(r["user_id"]) for r in rows]
    class_ids = [int(r["from_class_id"]) for r in rows if r.get("from_class_id")] + \
                [int(r["to_class_id"]) for r in rows]
    students = lm2db.students_by_ids(uids)
    classes = lm2db.classes_by_ids(class_ids)
    out = []
    for r in rows:
        s = students.get(int(r["user_id"])) or {}
        out.append({
            "id": r.get("id"),
            "user_id": r["user_id"],
            "display_name": s.get("display_name"),
            "from_class": (classes.get(int(r["from_class_id"])) or {}).get("name") if r.get("from_class_id") else "",
            "from_class_id": r.get("from_class_id"),
            "to_class": (classes.get(int(r["to_class_id"])) or {}).get("name") or "",
            "to_class_id": r.get("to_class_id"),
            "reason": r.get("reason"),
            "status": r.get("status"),
            "requested_by_email": r.get("requested_by_email"),
            "decided_by_email": r.get("decided_by_email"),
            "created_at": r.get("created_at"),
            "decided_at": r.get("decided_at"),
        })
    return {"ok": True, "requests": out}


def _create_transfer_request(user: dict, params: dict) -> dict:
    try:
        uid = int(params.get("user_id"))
        to_class_id = int(params.get("to_class_id"))
    except Exception:
        return {"ok": False, "error": "invalid_input"}
    student = lm2db.get_student(uid)
    if not student or not student.get("active"):
        return {"ok": False, "error": "student_not_found"}
    mem = lm2db.approved_membership(uid)
    if not mem:
        return {"ok": False, "error": "no_active_class"}
    to_cls = lm2db.get_class(to_class_id)
    if not to_cls or not to_cls.get("active"):
        return {"ok": False, "error": "class_not_found"}
    if int(mem["class_id"]) == int(to_class_id):
        return {"ok": False, "error": "same_class"}
    try:
        existing = sb_select_one("lm2_transfer_requests", {
            "user_id": f"eq.{uid}", "status": "eq.pending", "select": "id",
        })
    except Exception as exc:
        return {"ok": False, "error": f"needs_sql:{str(exc)[:120]}"}
    if existing:
        return {"ok": False, "error": "pending_exists"}
    reason = (params.get("reason") or "").strip()[:500] or None
    rows = sb_insert("lm2_transfer_requests", {
        "user_id": uid,
        "from_class_id": int(mem["class_id"]),
        "to_class_id": to_class_id,
        "reason": reason,
        "status": "pending",
        "requested_by_email": user.get("email"),
    })
    req_id = rows[0]["id"] if rows else None
    _audit(user, "create_transfer_request", str(uid), {"request_id": req_id, "to_class_id": to_class_id})
    return {"ok": True, "request_id": req_id}


def _approve_transfer_request(user: dict, params: dict) -> dict:
    try:
        req_id = int(params.get("request_id"))
    except Exception:
        return {"ok": False, "error": "invalid_request_id"}
    rows = sb_select("lm2_transfer_requests", {"id": f"eq.{req_id}", "limit": "1"})
    if not rows:
        return {"ok": False, "error": "request_not_found"}
    req_row = rows[0]
    if req_row.get("status") != "pending":
        return {"ok": False, "error": "request_not_pending"}
    reason = req_row.get("reason") or ""
    res = _change_class_impl(
        user, int(req_row["user_id"]), int(req_row["to_class_id"]),
        reason, "approve_transfer_request",
    )
    if not res.get("ok"):
        return res
    sb_patch("lm2_transfer_requests", {"id": f"eq.{req_id}"}, {
        "status": "approved", "decided_by_email": user.get("email"), "decided_at": utc_iso(),
    })
    return {"ok": True, "request_id": req_id, "from_class": res.get("from_class"), "to_class": res.get("to_class")}


def _reject_transfer_request(user: dict, params: dict) -> dict:
    try:
        req_id = int(params.get("request_id"))
    except Exception:
        return {"ok": False, "error": "invalid_request_id"}
    rows = sb_select("lm2_transfer_requests", {"id": f"eq.{req_id}", "limit": "1"})
    if not rows:
        return {"ok": False, "error": "request_not_found"}
    if rows[0].get("status") != "pending":
        return {"ok": False, "error": "request_not_pending"}
    sb_patch("lm2_transfer_requests", {"id": f"eq.{req_id}"}, {
        "status": "rejected", "decided_by_email": user.get("email"), "decided_at": utc_iso(),
    })
    _audit(user, "reject_transfer_request", str(req_id), {})
    return {"ok": True, "request_id": req_id}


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
    if action == "set_demo_mode":
        return _set_demo_mode(user, params)
    if action == "sync_now":
        return _sync_now(user)
    if action == "create_class":
        return _create_class(user, params)
    if action == "pending_memberships":
        return _pending_view()
    if action == "approve_pending":
        return _approve_pending(user, params)
    if action == "approve_all_pending":
        return _approve_all_pending(user, params)
    if action == "reject_pending":
        return _reject_pending(user, params)
    if action == "add_student":
        return _add_student(user, params)
    if action == "change_student_class":
        return _change_student_class(user, params)
    if action == "transfer_requests":
        return _transfer_requests()
    if action == "create_transfer_request":
        return _create_transfer_request(user, params)
    if action == "approve_transfer_request":
        return _approve_transfer_request(user, params)
    if action == "reject_transfer_request":
        return _reject_transfer_request(user, params)
    return {"ok": False, "error": "unknown_action"}
