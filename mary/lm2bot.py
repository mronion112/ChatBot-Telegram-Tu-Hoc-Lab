"""Little Mary v2 — bot Telegram rule-based (DM hoc vien + giao vien)."""
import random
import re
from datetime import date, datetime, timedelta

from . import content, lm2db, lm2report, lm2scoring, lm2sheets, tg
from .core import log_event, utc_iso, vn_dt, vn_today
from .i18n import t

CALLBACK_LESSON_KEYS = ["A1", "A2", "B1", "B2", "C1"]


def _t(lang: str | None, key: str, **kw) -> str:
    return t(lang or "vi", key, **kw)


def _btn(text: str, data: str) -> dict:
    return tg.btn(text, data)


def _send(chat_id: int, text: str, kb: list | None = None, force_reply: bool = False,
          placeholder: str | None = None):
    if force_reply:
        payload = {
            "chat_id": chat_id,
            "text": text,
            "reply_markup": {"force_reply": True},
            "disable_web_page_preview": True,
        }
        if placeholder:
            payload["reply_markup"]["input_field_placeholder"] = placeholder[:64]
        return tg.tg_call("sendMessage", payload)
    return tg.send_msg(chat_id, text, keyboard=kb)


def _show(chat_id: int, msg_id: int | None, text: str, kb: list | None = None) -> None:
    if msg_id:
        tg.edit_msg(chat_id, msg_id, text, kb)
    else:
        tg.send_msg(chat_id, text, keyboard=kb)


def _tg_display_name(tg_user: dict) -> str:
    name = " ".join(
        x for x in [tg_user.get("first_name") or "", tg_user.get("last_name") or ""] if x
    ).strip()
    return name or tg_user.get("username") or "Bạn"


def _username_of(tg_user: dict) -> str | None:
    return tg_user.get("username")


def _lang_of(student_or_none: dict | None) -> str:
    return (student_or_none or {}).get("lang") or "vi"


def _today_for(student: dict | None) -> date:
    uid = int((student or {}).get("user_id") or 0)
    offset = lm2db.demo_offset(uid) if uid else 0
    return vn_today() + timedelta(days=offset)


def _is_demo_student(student: dict | None) -> bool:
    uid = int((student or {}).get("user_id") or 0)
    return bool(uid and lm2db.is_demo_student(uid))


def _sync_demo_sheets(uid: int) -> None:
    if not uid:
        return
    try:
        if lm2db.is_demo_student(uid):
            res = lm2sheets.process_outbox(limit=50)
            log_event("lm2_demo_sheet_sync", user_id=uid, result=res)
    except Exception as exc:
        log_event("lm2_demo_sheet_sync_error", user_id=uid, error=str(exc))


def _knot_label(key: str) -> str:
    return content.knot_name(key) if key else "—"


# ============================================================
# Keyboards
# ============================================================

def _student_kb(lang: str, is_teacher: bool = False) -> list:
    rows = [
        [_btn(_t(lang, "lm2.btn.today"), "today"), _btn(_t(lang, "lm2.btn.tick"), "tick_open")],
        [_btn(_t(lang, "lm2.btn.progress"), "progress"), _btn(_t(lang, "lm2.btn.streak"), "streak")],
        [_btn(_t(lang, "lm2.btn.vocab"), "vocab"), _btn(_t(lang, "lm2.btn.notes"), "notes")],
        [_btn(_t(lang, "lm2.btn.time"), "reminder"), _btn(_t(lang, "lm2.btn.knot"), "knot")],
    ]
    if is_teacher:
        rows.append([_btn(_t(lang, "lm2.btn.teacher_mode"), "teacher_open")])
    rows.append([_btn(_t(lang, "lm2.btn.help"), "help")])
    return rows


def _teacher_kb(lang: str) -> list:
    return [
        [_btn(_t(lang, "lm2.btn.tclasses"), "tc|classes"),
         _btn(_t(lang, "lm2.btn.treport_today"), "tc|report_today")],
        [_btn(_t(lang, "lm2.btn.treport_date"), "tc|report_date"),
         _btn(_t(lang, "lm2.btn.tstudents"), "tc|students")],
        [_btn(_t(lang, "lm2.btn.tmove"), "tc|move"),
         _btn(_t(lang, "lm2.btn.tstreak"), "tc|streak")],
        [_btn(_t(lang, "lm2.btn.tcreate"), "tc|create"),
         _btn(_t(lang, "lm2.btn.tsettings"), "tc|settings")],
        [_btn(_t(lang, "lm2.btn.student_mode"), "student_open"),
         _btn(_t(lang, "lm2.btn.help"), "tc|help")],
    ]


def _home_kb(lang: str) -> list:
    return [[_btn(_t(lang, "lm2.btn.home"), "home_s")]]


def _teacher_home_kb(lang: str) -> list:
    return [[_btn(_t(lang, "lm2.btn.home"), "home_t")]]


def _knot_keyboard(lang: str, prefix: str, exclude: str | None = None) -> list:
    rows = []
    for k in content.knot_keys():
        if exclude and k == exclude:
            continue
        rows.append([_btn(content.knot_name(k), f"{prefix}|{k}")])
    return rows


def _class_name_by_id(class_id: int) -> str:
    cls = lm2db.get_class(class_id)
    return (cls or {}).get("name") or ""


# ============================================================
# Register log / events helpers
# ============================================================

def _enqueue_register_log(event: dict, student: dict | None, old_class_name: str,
                          new_class_name: str, actor_label: str) -> None:
    if not event or not event.get("id"):
        return
    values = lm2report.register_log_row(event, student, old_class_name, new_class_name, actor_label)
    lm2db.enqueue_outbox(
        lm2scoring.register_record_key(int(event["id"])),
        "register_log",
        {"values": values},
    )
    if student:
        _sync_demo_sheets(int(student.get("user_id") or 0))


def _log_profile_event(uid: int, student_after: dict, actor_label: str, meta: dict) -> None:
    mem = lm2db.active_membership(uid)
    class_id = int(mem["class_id"]) if mem else None
    class_name = _class_name_by_id(class_id) if class_id else ""
    event = lm2db.insert_event(
        uid, "PROFILE_UPDATED", class_id=class_id,
        cefr_level=student_after.get("cefr_level"), knot=student_after.get("knot"),
        reminder_time=student_after.get("reminder_time"), actor_id=uid, meta=meta,
    )
    _enqueue_register_log(event, student_after, "", class_name, actor_label)


# ============================================================
# Student dashboard / onboarding
# ============================================================

def _student_entry(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    """Mo dashboard hoc sinh neu da onboarding, nguoc lai bat dau privacy flow."""
    student = lm2db.get_student(uid)
    if student and student.get("onboarding_done"):
        student_dashboard(uid, chat_id, msg_id)
        return
    lm2db.set_session(uid, "ob_privacy", {})
    _show(
        chat_id,
        msg_id,
        _t("vi", "lm2.ob.privacy"),
        [[_btn(_t("vi", "lm2.btn.agree"), "ob|agree")]],
    )


def _start_onboarding(chat_id: int, uid: int) -> None:
    _student_entry(uid, chat_id, None)


def student_dashboard(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    student = lm2db.get_student(uid)
    if not student or not student.get("onboarding_done"):
        _start_onboarding(chat_id, uid)
        return
    lang = _lang_of(student)
    mem = lm2db.active_membership(uid)
    cls = lm2db.get_class(mem["class_id"]) if mem else None
    points = lm2db.points_total(uid)
    streak = lm2db.streak_state(uid)
    text = _t(
        lang, "lm2.student.dashboard",
        name=student.get("display_name") or "bạn",
        knot=_knot_label(student.get("knot")),
        level=student.get("cefr_level") or "—",
        class_name=(cls or {}).get("name") or "—",
        time=student.get("reminder_time") or content.default_reminder_time(),
        streak=int(streak.get("current_streak") or 0),
        points=points,
    )
    _show(chat_id, msg_id, text, _student_kb(lang, lm2db.is_teacher(uid)))


def _ask_name(chat_id: int, msg_id: int | None = None) -> None:
    kb = [[_btn(_t("vi", "lm2.btn.skip_name"), "ob|skip_name")]]
    _show(chat_id, msg_id, _t("vi", "lm2.ob.name"), kb)


def _class_picker_kb(classes: list[dict], prefix: str) -> list:
    return [[_btn(c["name"], f"{prefix}|{c['id']}")] for c in classes]


def _ask_class(chat_id: int, uid: int, payload: dict, msg_id: int | None = None) -> None:
    classes = lm2db.active_classes()
    if not classes:
        lm2db.clear_session(uid)
        _show(chat_id, msg_id, _t("vi", "lm2.ob.no_class"), _home_kb("vi"))
        return
    lm2db.set_session(uid, "ob_class", payload)
    _show(chat_id, msg_id, _t("vi", "lm2.ob.class"), _class_picker_kb(classes, "ob|class"))


def _ask_level(chat_id: int, uid: int, payload: dict, msg_id: int | None = None) -> None:
    lm2db.set_session(uid, "ob_level", payload)
    kb = [[_btn(level, f"ob|level|{level}") for level in content.cefr_levels()]]
    _show(chat_id, msg_id, _t("vi", "lm2.ob.level"), kb)


def _ask_knot(chat_id: int, uid: int, payload: dict, msg_id: int | None = None) -> None:
    lm2db.set_session(uid, "ob_knot", payload)
    _show(chat_id, msg_id, _t("vi", "lm2.ob.knot"), _knot_keyboard("vi", "ob|knot"))


def _ask_time(chat_id: int, uid: int, payload: dict, msg_id: int | None = None) -> None:
    lm2db.set_session(uid, "ob_time", payload)
    presets = ["07:00", "09:00", "10:00", "12:00", "18:00", "20:00"]
    rows = []
    for i in range(0, len(presets), 2):
        rows.append([_btn(x, f"ob|time|{x}") for x in presets[i:i + 2]])
    rows.append([_btn(_t("vi", "lm2.ob.time_custom"), "ob|time_custom")])
    _show(chat_id, msg_id, _t("vi", "lm2.ob.time"), rows)


def _ob_confirm_text(payload: dict) -> str:
    return _t(
        "vi", "lm2.ob.confirm",
        name=payload.get("display_name") or "—",
        class_name=payload.get("class_name") or "—",
        level=payload.get("cefr_level") or "—",
        knot=_knot_label(payload.get("knot") or ""),
        time=payload.get("reminder_time") or "10:00",
    )


def _show_ob_confirm(chat_id: int, uid: int, payload: dict, msg_id: int | None = None) -> None:
    lm2db.set_session(uid, "ob_confirm", payload)
    kb = [
        [_btn(_t("vi", "lm2.btn.confirm"), "ob|confirm")],
        [_btn(_t("vi", "lm2.btn.cancel"), "ob|cancel")],
    ]
    _show(chat_id, msg_id, _ob_confirm_text(payload), kb)


def _finish_onboarding(uid: int, chat_id: int, tg_user: dict, payload: dict, msg_id: int | None) -> None:
    existing = lm2db.get_student(uid)
    if existing and existing.get("onboarding_done"):
        lm2db.clear_session(uid)
        student_dashboard(uid, chat_id, msg_id)
        return
    class_id = int(payload["class_id"])
    cls = lm2db.get_class(class_id)
    if not cls or not cls.get("active"):
        _show(chat_id, msg_id, _t("vi", "lm2.ob.no_class"), _home_kb("vi"))
        lm2db.clear_session(uid)
        return
    lm2db.save_student(
        uid,
        {
            "username": _username_of(tg_user),
            "display_name": payload.get("display_name") or _tg_display_name(tg_user),
            "lang": "vi",
            "cefr_level": payload.get("cefr_level"),
            "knot": payload.get("knot"),
            "reminder_time": payload.get("reminder_time") or content.default_reminder_time(),
            "onboarding_done": True,
            "active": True,
        },
        insert=True,
    )
    lm2db.add_membership(uid, class_id)
    today = vn_today()
    result = lm2db.rpc("lm2_rpc_start_cycle", {
        "p_user_id": uid, "p_knot": payload.get("knot"), "p_start_date": today.isoformat(),
    })
    if not result.get("ok") and result.get("error") != "active_cycle_exists":
        log_event("lm2_start_cycle_failed", user_id=uid, result=result)
        _show(chat_id, msg_id, _t("vi", "lm2.err.generic"), _home_kb("vi"))
        return
    student = lm2db.get_student(uid) or {}
    event = lm2db.insert_event(
        uid, "REGISTERED", class_id=class_id,
        cefr_level=student.get("cefr_level"), knot=student.get("knot"),
        reminder_time=student.get("reminder_time"), actor_id=uid, meta={},
    )
    _enqueue_register_log(event, student, "", cls["name"], "student")
    lm2db.clear_session(uid)
    _show(chat_id, msg_id, _t("vi", "lm2.ob.done", name=student.get("display_name") or "bạn"), _home_kb("vi"))


def _handle_name_input(uid: int, chat_id: int, tg_user: dict, text: str, payload: dict) -> None:
    name = re.sub(r"\s+", " ", text.strip())
    if not name or len(name) > 80 or name.startswith("/"):
        tg.send_msg(chat_id, _t("vi", "lm2.ob.name_invalid"))
        return
    payload = dict(payload)
    payload["display_name"] = name
    _ask_class(chat_id, uid, payload)


# ============================================================
# Daily tasks / tick / rest
# ============================================================

def _ensure_assignment(uid: int, local_date: date) -> dict | None:
    student = lm2db.get_student(uid)
    if not student or not student.get("onboarding_done") or not student.get("active"):
        return None
    existing = lm2db.today_assignment(uid, local_date)
    if existing:
        return existing
    cycle = lm2db.active_cycle(uid)
    if not cycle:
        return None
    start_d = vn_dt(cycle["start_date"]).date()
    day_no = lm2scoring.day_no_for(start_d, local_date)
    if day_no < 1 or day_no > 7:
        return None
    mem = lm2db.active_membership(uid)
    if not mem:
        return None
    snapshot = content.task_snapshot(day_no, cycle["knot"])
    return lm2db.create_assignment(
        int(cycle["id"]), uid, int(mem["class_id"]), local_date, day_no, cycle["knot"],
        snapshot, content.content_version(),
    )


def _awaiting_kb(lang: str) -> list:
    rows = [[_btn(content.knot_name(k), f"nk|{k}")] for k in content.knot_keys()]
    rows.append([_btn(_t(lang, "lm2.btn.home"), "home_s")])
    return rows


def _daily_message(assignment: dict, lang: str) -> tuple[str, list]:
    day = int(assignment["day_no"])
    info = content.day_info(day)
    snap = assignment.get("tasks_snapshot") or {}
    tasks = sorted(snap.get("tasks") or [], key=lambda x: int(x.get("order") or 0))
    d = str(assignment.get("local_date"))[:10]
    lines = [
        _t(lang, "lm2.daily.header", day=day, title=info["title_vi"], intro=info["intro"],
           knot=_knot_label(assignment.get("knot") or "")),
        "",
    ]
    for idx, task in enumerate(tasks, 1):
        lines.append(f"{idx}. {task.get('title', '')}")
    text = "\n".join(lines)
    detail_row = [_btn(_t(lang, "lm2.btn.detail_n", n=i), f"d|{d}|{task['id']}")
                  for i, task in enumerate(tasks, 1)]
    kb = [
        detail_row,
        [_btn(_t(lang, "lm2.btn.tick"), f"tick|{d}")],
        [_btn(_t(lang, "lm2.btn.home"), "home_s")],
    ]
    return text, kb


def show_today(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    student = lm2db.get_student(uid)
    if not student or not student.get("onboarding_done"):
        _show(chat_id, msg_id, _t("vi", "lm2.err.no_student"), _home_kb("vi"))
        return
    lang = _lang_of(student)
    open_cycle = lm2db.open_cycle(uid)
    if open_cycle and open_cycle.get("status") == "awaiting_next":
        _show(chat_id, msg_id, _t(lang, "lm2.daily.awaiting"), _awaiting_kb(lang))
        return
    today = _today_for(student)
    assignment = _ensure_assignment(uid, today)
    if not assignment:
        _show(chat_id, msg_id, _t(lang, "lm2.daily.ended"), _home_kb(lang))
        return
    text, kb = _daily_message(assignment, lang)
    _show(chat_id, msg_id, text, kb)


def _snapshot_task_ids(assignment: dict) -> list[str]:
    snap = assignment.get("tasks_snapshot") or {}
    return [str(x) for x in (snap.get("task_ids") or [])]


def _tick_keyboard(assignment: dict, ticks: set[str], lang: str) -> list:
    tasks = sorted((assignment.get("tasks_snapshot") or {}).get("tasks") or [],
                   key=lambda x: int(x.get("order") or 0))
    d = str(assignment.get("local_date"))[:10]
    rows = []
    for task in tasks:
        mark = "☑️" if task["id"] in ticks else "⬜"
        rows.append([_btn(f"{mark} {task.get('title', '')}", f"t|{d}|{task['id']}")])
    rows.append([_btn(_t(lang, "lm2.tick.confirm", n=len(ticks)), f"c|{d}")])
    rows.append([_btn(_t(lang, "lm2.btn.rest"), f"r|{d}")])
    rows.append([_btn(_t(lang, "lm2.btn.home"), "home_s")])
    return rows


def _tick_text(student: dict, assignment: dict, status: dict | None, lang: str) -> str:
    text = _t(lang, "lm2.tick.prompt")
    if status and status.get("status") == "COMPLETED":
        text += "\n\n" + _t(lang, "lm2.tick.prompt_confirmed")
    elif status and status.get("status") == "REST_DAY":
        text += "\n\n" + _t(lang, "lm2.tick.prompt_rested")
    return text


def _effective_ticks(assignment: dict, status: dict | None) -> set[str]:
    ticks = {str(r["task_id"]) for r in lm2db.ticks_for_assignment(assignment["id"])}
    if not ticks and status and status.get("status") == "COMPLETED":
        ticks = {str(r["task_id"]) for r in lm2db.completions_for_assignment(assignment["id"])}
    return ticks


def show_tick(uid: int, chat_id: int, local_date: date, msg_id: int | None = None) -> None:
    student = lm2db.get_student(uid)
    if not student or not student.get("onboarding_done"):
        _show(chat_id, msg_id, _t("vi", "lm2.err.no_student"), _home_kb("vi"))
        return
    lang = _lang_of(student)
    assignment = _ensure_assignment(uid, local_date)
    if not assignment:
        _show(chat_id, msg_id, _t(lang, "lm2.tick.not_found"), _home_kb(lang))
        return
    status = lm2db.day_status(uid, local_date)
    ticks = _effective_ticks(assignment, status)
    _show(chat_id, msg_id, _tick_text(student, assignment, status, lang), _tick_keyboard(assignment, ticks, lang))


def _enqueue_daily_if_exists(uid: int, local_date: date) -> None:
    assignment = lm2db.today_assignment(uid, local_date)
    if assignment:
        lm2db.enqueue_daily_record(int(assignment["class_id"]), uid, local_date)
        _sync_demo_sheets(uid)


def _send_badge_congrats(uid: int, lang: str, newly: list[dict]) -> None:
    if not newly:
        return
    student = lm2db.get_student(uid) or {}
    if student.get("is_mock"):
        return
    for item in newly:
        tg.send_msg(uid, _t(lang, "lm2.badge.congrats", name=item["badge_name"], days=item["milestone_days"]))


def _confirm_day_callback(uid: int, chat_id: int, msg_id: int | None, cb_id: str, d: date) -> None:
    student = lm2db.get_student(uid)
    lang = _lang_of(student)
    today = _today_for(student)
    if d != today:
        tg.answer_cb(cb_id, _t(lang, "lm2.tick.date_closed"), alert=True)
        return
    assignment = lm2db.today_assignment(uid, d)
    if not assignment:
        tg.answer_cb(cb_id, _t(lang, "lm2.tick.not_found"), alert=True)
        return
    status = lm2db.day_status(uid, d)
    ticks = _effective_ticks(assignment, status)
    if not ticks:
        tg.answer_cb(cb_id, _t(lang, "lm2.tick.need_one"), alert=True)
        return
    result = lm2db.rpc("lm2_rpc_confirm_day", {
        "p_user_id": uid, "p_local_date": d.isoformat(), "p_task_ids": sorted(ticks),
    })
    if not result.get("ok"):
        err = result.get("error") or "error"
        tg.answer_cb(cb_id, _t(lang, "lm2.tick.date_closed") if err == "date_closed" else _t(lang, "lm2.tick.not_found"), alert=True)
        if msg_id:
            show_tick(uid, chat_id, d, msg_id)
        return
    _enqueue_daily_if_exists(uid, d)
    newly = lm2db.award_milestones(uid, int(result.get("current_streak") or 0))
    if int(result.get("already_completed") or 0):
        text = _t(lang, "lm2.tick.confirmed_again", streak=int(result.get("current_streak") or 0))
        tg.answer_cb(cb_id, _t(lang, "lm2.tick.confirmed_again", streak=int(result.get("current_streak") or 0)))
    else:
        text = _t(
            lang, "lm2.tick.confirmed",
            n=int(result.get("completed_count") or len(ticks)),
            points=int(result.get("points_awarded") or 5),
            streak=int(result.get("current_streak") or 0),
        )
        tg.answer_cb(cb_id, _t(lang, "lm2.btn.confirm"))
    kb = [
        [_btn(_t(lang, "lm2.btn.edit"), f"tick|{d.isoformat()}")],
        [_btn(_t(lang, "lm2.btn.home"), "home_s")],
    ]
    if msg_id:
        tg.edit_msg(chat_id, msg_id, text, kb)
    else:
        tg.send_msg(chat_id, text, keyboard=kb)
    _send_badge_congrats(uid, lang, newly)


def _rest_day_callback(uid: int, chat_id: int, msg_id: int | None, cb_id: str, d: date) -> None:
    student = lm2db.get_student(uid)
    lang = _lang_of(student)
    today = _today_for(student)
    if d != today:
        tg.answer_cb(cb_id, _t(lang, "lm2.tick.date_closed"), alert=True)
        return
    result = lm2db.rpc("lm2_rpc_mark_rest", {"p_user_id": uid, "p_local_date": d.isoformat()})
    if not result.get("ok"):
        err = result.get("error") or "error"
        msg = _t(lang, "lm2.tick.rest_completed") if err == "already_completed" else _t(lang, "lm2.tick.date_closed")
        tg.answer_cb(cb_id, msg, alert=True)
        return
    _enqueue_daily_if_exists(uid, d)
    tg.answer_cb(cb_id, _t(lang, "lm2.btn.rest"))
    text = _t(lang, "lm2.tick.rest_done")
    if msg_id:
        tg.edit_msg(chat_id, msg_id, text, _home_kb(lang))
    else:
        tg.send_msg(chat_id, text, keyboard=_home_kb(lang))


def _task_detail_callback(uid: int, chat_id: int, d: date, task_id: str) -> None:
    student = lm2db.get_student(uid)
    lang = _lang_of(student)
    assignment = lm2db.today_assignment(uid, d)
    if not assignment:
        tg.send_msg(chat_id, _t(lang, "lm2.tick.not_found"))
        return
    snap = assignment.get("tasks_snapshot") or {}
    task = next((x for x in (snap.get("tasks") or []) if x.get("id") == task_id), None)
    if not task:
        tg.send_msg(chat_id, _t(lang, "lm2.task.not_found"))
        return
    text = _t(lang, "lm2.task.detail", title=task.get("title", ""), description=task.get("description", ""))
    kb = [[_btn(_t(lang, "lm2.btn.tick"), f"tick|{d.isoformat()}")], [_btn(_t(lang, "lm2.btn.back"), f"today")]]
    tg.send_msg(chat_id, text, keyboard=kb)


def _toggle_tick_callback(uid: int, chat_id: int, msg_id: int | None, cb_id: str, d: date, task_id: str) -> None:
    student = lm2db.get_student(uid)
    lang = _lang_of(student)
    today = _today_for(student)
    if d != today:
        tg.answer_cb(cb_id, _t(lang, "lm2.tick.date_closed"), alert=True)
        return
    assignment = lm2db.today_assignment(uid, d)
    if not assignment:
        tg.answer_cb(cb_id, _t(lang, "lm2.tick.not_found"), alert=True)
        return
    if task_id not in _snapshot_task_ids(assignment):
        tg.answer_cb(cb_id, _t(lang, "lm2.task.not_found"), alert=True)
        return
    lm2db.toggle_tick(assignment["id"], uid, task_id)
    tg.answer_cb(cb_id, "")
    show_tick(uid, chat_id, d, msg_id)


# ============================================================
# Progress / streak / notes / settings / vocab
# ============================================================

def _progress_text(student: dict, cycle: dict, lang: str) -> str:
    statuses = lm2db.cycle_statuses(cycle["id"])
    by_day = {int(s.get("day_no") or 0): s for s in statuses}
    start_d = vn_dt(cycle["start_date"]).date()
    today = _today_for(student)
    lines = [_t(lang, "lm2.progress.title", start=lm2scoring.ddmmyyyy(start_d),
                 day=max(1, min(7, lm2scoring.day_no_for(start_d, today))))]
    for day in range(1, 8):
        d = start_d + timedelta(days=day - 1)
        st = by_day.get(day)
        if st:
            status = st.get("status")
            if status == "COMPLETED":
                desc = _t(lang, "lm2.status.completed", count=int(st.get("completed_count") or 0))
            elif status == "REST_DAY":
                desc = _t(lang, "lm2.status.rest")
            else:
                desc = _t(lang, "lm2.status.unconfirmed")
        elif d < today:
            desc = _t(lang, "lm2.status.unconfirmed")
        elif d == today:
            desc = _t(lang, "lm2.status.pending_today")
        else:
            desc = _t(lang, "lm2.status.upcoming")
        lines.append(_t(lang, "lm2.progress.line", day=day, date=lm2scoring.ddmmyyyy(d), status=desc))
    streak = lm2db.streak_state(student["user_id"])
    lines.append("")
    lines.append(_t(lang, "lm2.progress.footer", points=lm2db.points_total(student["user_id"]),
                    streak=int(streak.get("current_streak") or 0)))
    return "\n".join(lines)


def show_progress(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    student = lm2db.get_student(uid)
    if not student or not student.get("onboarding_done"):
        _show(chat_id, msg_id, _t("vi", "lm2.err.no_student"), _home_kb("vi"))
        return
    lang = _lang_of(student)
    cycle = lm2db.active_cycle(uid)
    if not cycle:
        open_cycle = lm2db.open_cycle(uid)
        if open_cycle and open_cycle.get("status") == "awaiting_next":
            _show(chat_id, msg_id, _t(lang, "lm2.progress.awaiting"), _awaiting_kb(lang))
        else:
            _show(chat_id, msg_id, _t(lang, "lm2.progress.no_cycle"), _home_kb(lang))
        return
    kb = [[_btn(_t(lang, "lm2.btn.today"), "today")], [_btn(_t(lang, "lm2.btn.home"), "home_s")]]
    _show(chat_id, msg_id, _progress_text(student, cycle, lang), kb)


def _streak_text(student: dict, lang: str) -> str:
    uid = int(student["user_id"])
    streak = lm2db.streak_state(uid)
    cur = int(streak.get("current_streak") or 0)
    longest = int(streak.get("longest_streak") or 0)
    badges = lm2db.badges_for(uid)
    badge_text = ", ".join(str(b.get("badge_name") or "") for b in badges if b.get("badge_name")) or _t(lang, "lm2.streak.no_badges")
    nxt = lm2scoring.next_milestone(cur, content.badge_milestones())
    next_text = _t(lang, "lm2.streak.next", days=nxt["days"], name=nxt["name"]) if nxt else _t(lang, "lm2.streak.no_next")
    points = lm2db.points_total(uid)
    mem = lm2db.active_membership(uid)
    rank_text = "—"
    board_lines: list[str] = []
    if mem:
        students = [s for s, _ in lm2db.class_students(int(mem["class_id"]))]
        uids = [int(s["user_id"]) for s in students]
        board = lm2report.class_leaderboard(
            students, lm2db.class_points_totals(uids), lm2db.streak_by_users(uids), lm2db.badges_by_users(uids)
        )
        for item in board:
            if item["user_id"] == uid:
                rank_text = f"#{item['rank']}/{len(board)}"
                break
        if board:
            board_lines.append("")
            board_lines.append(_t(lang, "lm2.streak.board_title"))
            for item in board[:5]:
                board_lines.append(_t(
                    lang, "lm2.streak.board_line", rank=item["rank"], name=item["name"],
                    points=item["points"], streak=item["current_streak"], long=item["longest_streak"],
                ))
    text = _t(
        lang, "lm2.streak.title", cur=cur, long=longest, next=next_text,
        badges=badge_text, rank=rank_text, points=points,
    )
    if board_lines:
        text += "\n" + "\n".join(board_lines)
    return text


def show_streak(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    student = lm2db.get_student(uid)
    if not student or not student.get("onboarding_done"):
        _show(chat_id, msg_id, _t("vi", "lm2.err.no_student"), _home_kb("vi"))
        return
    lang = _lang_of(student)
    _show(chat_id, msg_id, _streak_text(student, lang), _home_kb(lang))


def _notes_text(student: dict, lang: str) -> str:
    notes = lm2db.recent_notes(int(student["user_id"]), 10)
    lines = [_t(lang, "lm2.notes.title")]
    if not notes:
        lines.append(_t(lang, "lm2.notes.empty"))
    else:
        for n in notes:
            try:
                day = vn_dt(n.get("local_date")).date()
                day_text = lm2scoring.ddmmyyyy(day)
            except Exception:
                day_text = str(n.get("local_date") or "")
            text = str(n.get("text") or "").strip()
            lines.append(_t(lang, "lm2.notes.line", date=day_text, text=text))
    return "\n".join(lines)


def show_notes(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    student = lm2db.get_student(uid)
    if not student or not student.get("onboarding_done"):
        _show(chat_id, msg_id, _t("vi", "lm2.err.no_student"), _home_kb("vi"))
        return
    lang = _lang_of(student)
    kb = [
        [_btn(_t(lang, "lm2.notes.btn_new"), "note_new")],
        [_btn(_t(lang, "lm2.btn.home"), "home_s")],
    ]
    _show(chat_id, msg_id, _notes_text(student, lang), kb)


def _save_note_from_text(uid: int, chat_id: int, text: str, lang: str) -> bool:
    if not lm2db.allow_action(uid, "note", 1):
        tg.send_msg(chat_id, _t(lang, "lm2.err.rate_limited"))
        return False
    note_text = (text or "").strip()
    if not note_text:
        tg.send_msg(chat_id, _t(lang, "lm2.notes.empty_text"))
        return False
    if len(note_text) > 500:
        tg.send_msg(chat_id, _t(lang, "lm2.notes.too_long"))
        return False
    student = lm2db.get_student(uid) or {}
    today = _today_for(student)
    cycle = lm2db.active_cycle(uid)
    day_no = None
    cycle_id = None
    if cycle:
        cycle_id = int(cycle["id"])
        start_d = vn_dt(cycle["start_date"]).date()
        n = lm2scoring.day_no_for(start_d, today)
        if 1 <= n <= 7:
            day_no = n
    mem = lm2db.active_membership(uid)
    class_id = int(mem["class_id"]) if mem else None
    lm2db.add_note(uid, today, note_text, cycle_id, day_no, class_id)
    _enqueue_daily_if_exists(uid, today)
    tg.send_msg(chat_id, _t(lang, "lm2.notes.saved"))
    return True


def _reminder_menu(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    student = lm2db.get_student(uid)
    if not student or not student.get("onboarding_done"):
        _show(chat_id, msg_id, _t("vi", "lm2.err.no_student"), _home_kb("vi"))
        return
    lang = _lang_of(student)
    current = student.get("reminder_time") or content.default_reminder_time()
    presets = ["07:00", "09:00", "10:00", "12:00", "18:00", "20:00"]
    rows = []
    for i in range(0, len(presets), 2):
        rows.append([_btn(x, f"reminder_set|{x}") for x in presets[i:i + 2]])
    rows.append([_btn(_t(lang, "lm2.reminder.custom"), "reminder_custom")])
    rows.append([_btn(_t(lang, "lm2.btn.home"), "home_s")])
    _show(chat_id, msg_id, _t(lang, "lm2.reminder.title", time=current), rows)


def _set_reminder(uid: int, chat_id: int, msg_id: int | None, new_time: str) -> None:
    student = lm2db.get_student(uid)
    if not student:
        return
    lang = _lang_of(student)
    if lm2scoring.parse_hhmm(new_time) is None:
        _show(chat_id, msg_id, _t(lang, "lm2.reminder.invalid"), _home_kb(lang))
        return
    lm2db.save_student(uid, {"reminder_time": new_time})
    student_after = lm2db.get_student(uid) or {}
    _log_profile_event(uid, student_after, "student", {"reminder_time": new_time})
    _show(chat_id, msg_id, _t(lang, "lm2.reminder.updated", time=new_time), _home_kb(lang))


def _knot_menu(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    student = lm2db.get_student(uid)
    if not student or not student.get("onboarding_done"):
        _show(chat_id, msg_id, _t("vi", "lm2.err.no_student"), _home_kb("vi"))
        return
    lang = _lang_of(student)
    rows = [[_btn(content.knot_name(k), f"knot_set|{k}")] for k in content.knot_keys()]
    rows.append([_btn(_t(lang, "lm2.btn.home"), "home_s")])
    _show(chat_id, msg_id, _t(lang, "lm2.knot.title"), rows)


def _next_cycle_start(open_cycle: dict, today: date | None = None) -> date:
    prev_start = vn_dt(open_cycle["start_date"]).date()
    planned = prev_start + timedelta(days=7)
    return max(today or vn_today(), planned)


def _set_next_knot(uid: int, chat_id: int, msg_id: int | None, knot: str) -> None:
    student = lm2db.get_student(uid)
    if not student or knot not in content.knot_keys():
        return
    lang = _lang_of(student)
    lm2db.save_student(uid, {"next_knot": knot})
    open_cycle = lm2db.open_cycle(uid)
    if open_cycle and open_cycle.get("status") == "awaiting_next":
        start_d = _next_cycle_start(open_cycle, _today_for(student))
        res = lm2db.rpc("lm2_rpc_start_cycle", {
            "p_user_id": uid, "p_knot": knot, "p_start_date": start_d.isoformat(),
        })
        if res.get("ok"):
            lm2db.save_student(uid, {"next_knot": None, "knot": knot})
            _show(chat_id, msg_id,
                  _t(lang, "lm2.knot.awaiting_saved", knot=content.knot_name(knot),
                     date=lm2scoring.ddmmyyyy(start_d)),
                  _home_kb(lang))
            return
    student_after = lm2db.get_student(uid) or {}
    _log_profile_event(uid, student_after, "student", {"next_knot": knot})
    _show(chat_id, msg_id, _t(lang, "lm2.knot.saved", knot=content.knot_name(knot)), _home_kb(lang))


def _level_menu(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    student = lm2db.get_student(uid)
    if not student:
        return
    lang = _lang_of(student)
    kb = [[_btn(level, f"level_set|{level}") for level in content.cefr_levels()],
          [_btn(_t(lang, "lm2.btn.back"), "settings")]]
    _show(chat_id, msg_id, _t(lang, "lm2.level.title", level=student.get("cefr_level") or "—"), kb)


def _set_level(uid: int, chat_id: int, msg_id: int | None, level: str) -> None:
    student = lm2db.get_student(uid)
    if not student or level not in content.cefr_levels():
        return
    lang = _lang_of(student)
    lm2db.save_student(uid, {"cefr_level": level})
    student_after = lm2db.get_student(uid) or {}
    _log_profile_event(uid, student_after, "student", {"cefr_level": level})
    _show(chat_id, msg_id, _t(lang, "lm2.level.updated", level=level), _home_kb(lang))


def _student_settings(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    student = lm2db.get_student(uid)
    if not student:
        return
    lang = _lang_of(student)
    mem = lm2db.active_membership(uid)
    cls = lm2db.get_class(mem["class_id"]) if mem else None
    text = _t(
        lang, "lm2.settings.student",
        name=student.get("display_name") or "",
        class_name=(cls or {}).get("name") or "—",
        level=student.get("cefr_level") or "—",
        knot=_knot_label(student.get("knot")),
        time=student.get("reminder_time") or content.default_reminder_time(),
    )
    kb = [
        [_btn(_t(lang, "lm2.btn.time"), "reminder"), _btn(_t(lang, "lm2.btn.knot"), "knot")],
        [_btn(_t(lang, "lm2.btn.level"), "level")],
        [_btn(_t(lang, "lm2.btn.home"), "home_s")],
    ]
    _show(chat_id, msg_id, text, kb)


# ---------- vocabulary ----------

def _vocab_menu(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    student = lm2db.get_student(uid)
    if not student or not student.get("onboarding_done"):
        _show(chat_id, msg_id, _t("vi", "lm2.err.no_student"), _home_kb("vi"))
        return
    lang = _lang_of(student)
    kb = [
        [_btn(_t(lang, "lm2.vocab.sugg3"), "v|sugg|3"), _btn(_t(lang, "lm2.vocab.sugg5"), "v|sugg|5"),
         _btn(_t(lang, "lm2.vocab.sugg10"), "v|sugg|10")],
        [_btn(_t(lang, "lm2.vocab.input"), "v|input"), _btn(_t(lang, "lm2.vocab.list"), "v|list")],
        [_btn(_t(lang, "lm2.vocab.quiz"), "v|quiz")],
        [_btn(_t(lang, "lm2.btn.home"), "home_s")],
    ]
    _show(chat_id, msg_id, _t(lang, "lm2.vocab.menu", level=student.get("cefr_level") or "—"), kb)


def _vocab_suggestions(uid: int, chat_id: int, msg_id: int | None, n: int) -> None:
    student = lm2db.get_student(uid)
    if not student:
        return
    lang = _lang_of(student)
    n = max(1, min(20, n))
    level = student.get("cefr_level") or "A1"
    saved = {str(v.get("word_text") or "").lower() for v in lm2db.student_vocab(uid, 200)}
    pool = [w for w in content.vocab_words_for_level(level) if w["word"].lower() not in saved]
    if not pool:
        _show(chat_id, msg_id, _t(lang, "lm2.vocab.sugg_empty"), _home_kb(lang))
        return
    picked = pool[:n]
    words = content.vocabulary_words()
    lines = [_t(lang, "lm2.vocab.sugg_title", n=len(picked), level=level)]
    kb = []
    for idx_in_bank, w in enumerate(words):
        if w in picked:
            lines.append(_t(lang, "lm2.vocab.sugg_line", n=len(kb) + 1, word=w["word"],
                             pos=w.get("pos") or "", ipa=w.get("ipa") or "", meaning=w.get("meaning_vi") or ""))
            label = f"➕ {w['word']}"
            if len(label) > 40:
                label = label[:39] + "…"
            kb.append([_btn(label, f"v|add|{idx_in_bank}")])
    kb.append([_btn(_t(lang, "lm2.btn.back"), "vocab")])
    _show(chat_id, msg_id, "\n".join(lines), kb)


def _vocab_add(uid: int, chat_id: int, cb_id: str, bank_index: int) -> None:
    student = lm2db.get_student(uid)
    if not student:
        tg.answer_cb(cb_id, _t("vi", "lm2.err.no_student"), alert=True)
        return
    lang = _lang_of(student)
    words = content.vocabulary_words()
    if bank_index < 0 or bank_index >= len(words):
        tg.answer_cb(cb_id, _t(lang, "lm2.vocab.input_invalid"), alert=True)
        return
    word = words[bank_index]
    today = _today_for(student)
    added = lm2db.add_student_vocab(
        uid, today, word["word"], meaning_vi=word.get("meaning_vi"),
        ipa=word.get("ipa"), cefr=word.get("cefr"), pos=word.get("pos"),
        example_en=word.get("example_en") or None, topic=word.get("topic") or "general",
        added_by="student",
    )
    _enqueue_daily_if_exists(uid, today)
    if added:
        tg.answer_cb(cb_id, _t(lang, "lm2.vocab.added", word=word["word"]))
    else:
        tg.answer_cb(cb_id, _t(lang, "lm2.vocab.already"))


def _vocab_list(uid: int, chat_id: int, msg_id: int | None) -> None:
    student = lm2db.get_student(uid)
    if not student:
        return
    lang = _lang_of(student)
    rows_db = lm2db.student_vocab(uid, 10)
    if not rows_db:
        _show(chat_id, msg_id, _t(lang, "lm2.vocab.list_empty"), _home_kb(lang))
        return
    lines = [_t(lang, "lm2.vocab.list_title", n=len(rows_db))]
    kb = []
    for row in rows_db:
        meaning = row.get("meaning_vi") or _t(lang, "lm2.vocab.no_meaning")
        ipa = row.get("ipa") or ""
        lines.append(_t(lang, "lm2.vocab.list_line", word=row.get("word_text") or "", meaning=meaning, ipa=ipa))
        label = f"🔁 {row.get('word_text') or ''}"
        if len(label) > 38:
            label = label[:37] + "…"
        kb.append([_btn(label, f"v|rev|{row['id']}")])
    kb.append([_btn(_t(lang, "lm2.btn.back"), "vocab")])
    _show(chat_id, msg_id, "\n".join(lines), kb)


def _vocab_review(uid: int, chat_id: int, cb_id: str, row_id: int) -> None:
    student = lm2db.get_student(uid)
    lang = _lang_of(student)
    row = lm2db.mark_vocab_reviewed(uid, row_id)
    if not row:
        tg.answer_cb(cb_id, _t(lang, "lm2.err.generic"), alert=True)
        return
    tg.answer_cb(cb_id, _t(lang, "lm2.vocab.rev_done", word=row.get("word_text") or ""))


def _vocab_save_input(uid: int, chat_id: int, text: str) -> None:
    student = lm2db.get_student(uid)
    lang = _lang_of(student)
    if not lm2db.allow_action(uid, "vocab_input", 2):
        tg.send_msg(chat_id, _t(lang, "lm2.err.rate_limited"))
        return
    word = (text or "").strip()
    if not word or len(word) > 80:
        tg.send_msg(chat_id, _t(lang, "lm2.vocab.input_invalid"))
        return
    today = _today_for(student)
    added = lm2db.add_student_vocab(
        uid, today, word, meaning_vi=None, ipa=None, cefr=(student or {}).get("cefr_level"),
        added_by="student",
    )
    _enqueue_daily_if_exists(uid, today)
    lm2db.clear_session(uid)
    if added:
        tg.send_msg(chat_id, _t(lang, "lm2.vocab.input_saved", word=word))
    else:
        tg.send_msg(chat_id, _t(lang, "lm2.vocab.already"))


def _vocab_quiz_start(uid: int, chat_id: int, msg_id: int | None) -> None:
    student = lm2db.get_student(uid)
    if not student:
        return
    lang = _lang_of(student)
    saved = [v for v in lm2db.student_vocab(uid, 50) if str(v.get("meaning_vi") or "").strip()]
    if not saved:
        _show(chat_id, msg_id, _t(lang, "lm2.vocab.quiz_none"), _home_kb(lang))
        return
    rng = random.Random(f"{uid}:{_today_for(student).isoformat()}:{len(saved)}")
    target = rng.choice(saved)
    correct = str(target.get("meaning_vi")).strip()
    level = student.get("cefr_level") or "A1"
    bank_meanings = [w["meaning_vi"] for w in content.vocab_words_for_level(level)
                     if w["meaning_vi"].strip() and w["meaning_vi"].strip() != correct]
    distractors = []
    seen = {correct}
    for m in bank_meanings:
        if m in seen:
            continue
        seen.add(m)
        distractors.append(m)
    rng.shuffle(distractors)
    distractors = distractors[:3]
    while len(distractors) < 3:
        fallback = ["một ý hoàn toàn khác", "kết quả không xác định", "một việc không liên quan"]
        for f in fallback:
            if f not in seen and len(distractors) < 3:
                seen.add(f)
                distractors.append(f)
    options = [correct] + distractors
    rng.shuffle(options)
    payload = {
        "word": target.get("word_text") or "",
        "correct": correct,
        "options": options,
    }
    lm2db.set_session(uid, "vocab_quiz", payload)
    kb = []
    for i, opt in enumerate(options):
        label = f"{i + 1}. {opt}"
        if len(label) > 45:
            label = label[:44] + "…"
        kb.append([_btn(label, f"v|ans|{i}")])
    _show(chat_id, msg_id, _t(lang, "lm2.vocab.quiz_q", word=payload["word"]), kb)


def _vocab_quiz_answer(uid: int, chat_id: int, msg_id: int | None, cb_id: str, idx: int) -> None:
    session = lm2db.get_session(uid)
    if not session or session.get("state") != "vocab_quiz":
        tg.answer_cb(cb_id, _t("vi", "lm2.vocab.quiz_expired"), alert=True)
        return
    payload = session.get("payload") or {}
    options = payload.get("options") or []
    correct = str(payload.get("correct") or "")
    word = str(payload.get("word") or "")
    if idx < 0 or idx >= len(options):
        tg.answer_cb(cb_id, _t("vi", "lm2.vocab.quiz_expired"), alert=True)
        return
    chosen = str(options[idx])
    student = lm2db.get_student(uid) or {}
    lang = _lang_of(student)
    lm2db.clear_session(uid)
    if chosen == correct:
        text = _t(lang, "lm2.vocab.quiz_correct", word=word, meaning=correct)
        tg.answer_cb(cb_id, _t(lang, "lm2.vocab.quiz_correct_short"))
    else:
        text = _t(lang, "lm2.vocab.quiz_wrong", word=word, meaning=correct)
        tg.answer_cb(cb_id, _t(lang, "lm2.vocab.quiz_wrong_short"), alert=True)
    if msg_id:
        tg.edit_msg(chat_id, msg_id, text, _home_kb(lang))
    else:
        tg.send_msg(chat_id, text, keyboard=_home_kb(lang))


# ============================================================
# Day 7 next knot
# ============================================================

def _day7_choose(uid: int, chat_id: int, msg_id: int | None, cb_id: str, knot: str) -> None:
    student = lm2db.get_student(uid)
    if not student or knot not in content.knot_keys():
        tg.answer_cb(cb_id, _t("vi", "lm2.err.generic"), alert=True)
        return
    lang = _lang_of(student)
    open_cycle = lm2db.open_cycle(uid)
    if not open_cycle or open_cycle.get("status") != "awaiting_next":
        tg.answer_cb(cb_id, _t(lang, "lm2.day7.already"), alert=True)
        return
    res = lm2db.rpc("lm2_rpc_start_cycle", {
        "p_user_id": uid, "p_knot": knot,
        "p_start_date": _next_cycle_start(open_cycle, _today_for(student)).isoformat(),
    })
    if not res.get("ok"):
        tg.answer_cb(cb_id, _t(lang, "lm2.day7.already"), alert=True)
        return
    lm2db.save_student(uid, {"next_knot": None, "knot": knot})
    tg.answer_cb(cb_id, "")
    start_d = _next_cycle_start(open_cycle, _today_for(student))
    text = _t(lang, "lm2.day7.chosen", knot=content.knot_name(knot), date=lm2scoring.ddmmyyyy(start_d))
    if msg_id:
        tg.edit_msg(chat_id, msg_id, text, _home_kb(lang))
    else:
        tg.send_msg(chat_id, text, keyboard=_home_kb(lang))


def _finalize_demo_cycle(uid: int, chat_id: int, student: dict, cycle: dict) -> None:
    lang = _lang_of(student)
    start_d = vn_dt(cycle["start_date"]).date()
    enqueued = False
    for day in range(1, 8):
        d = start_d + timedelta(days=day - 1)
        asg = lm2db.today_assignment(uid, d)
        if asg and not lm2db.day_status(uid, d):
            if lm2db.close_day_unconfirmed(asg):
                lm2db.enqueue_daily_record(int(asg["class_id"]), uid, d)
                enqueued = True
    if enqueued:
        _sync_demo_sheets(uid)
    statuses = lm2db.cycle_statuses(int(cycle["id"]))
    total = lm2db.points_total(uid)
    streak = lm2db.streak_state(uid)
    badges = lm2db.badges_for(uid)
    lm2db.patch_cycle(int(cycle["id"]), {"status": "awaiting_next", "summary_sent_at": utc_iso()})
    text = lm2report.day7_summary_text(student, cycle, statuses, total, streak, badges, with_choice=True)
    tg.send_msg(chat_id, text, keyboard=_awaiting_kb(lang))


# ============================================================
# Teacher flows
# ============================================================

def _teacher_dashboard(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    row = lm2db.teacher_row(uid) or {}
    name = row.get("display_name") or f"ID {uid}"
    classes = lm2db.assigned_classes(uid)
    text = _t("vi", "lm2.teacher.dashboard", name=name, n=len(classes))
    _show(chat_id, msg_id, text, _teacher_kb("vi"))


def _teacher_classes_view(uid: int, chat_id: int, msg_id: int | None) -> None:
    classes = lm2db.assigned_classes(uid)
    if not classes:
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.no_classes"), _teacher_home_kb("vi"))
        return
    lines = [_t("vi", "lm2.teacher.classes_title", n=len(classes))]
    for cls in classes:
        students = lm2db.class_students(int(cls["id"]))
        sync_map = {"ready": "đã đồng bộ", "pending": "đang chờ đồng bộ", "error": "lỗi đồng bộ"}
        lines.append(_t(
            "vi", "lm2.teacher.class_line", name=cls["name"], students=len(students),
            sheet=sync_map.get(cls.get("sheet_sync_status") or "pending", "đang chờ đồng bộ"),
        ))
    _show(chat_id, msg_id, "\n".join(lines), _teacher_home_kb("vi"))


def _teacher_class_picker(uid: int, chat_id: int, msg_id: int | None, prefix: str, title_key: str) -> None:
    classes = lm2db.assigned_classes(uid)
    if not classes:
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.no_classes"), _teacher_home_kb("vi"))
        return
    kb = [[_btn(cls["name"], f"{prefix}|{cls['id']}")] for cls in classes]
    kb.append([_btn(_t("vi", "lm2.btn.home"), "home_t")])
    _show(chat_id, msg_id, _t("vi", title_key), kb)


def _teacher_create_prompt(uid: int, chat_id: int) -> None:
    lm2db.set_session(uid, "class_name", {})
    _send(chat_id, _t("vi", "lm2.teacher.create_prompt"), force_reply=True,
          placeholder="Class 2026-4")


def _teacher_validate_new_class(uid: int, chat_id: int, text: str) -> None:
    ok, err, name, sheet_name = lm2scoring.validate_class_name(text)
    if not ok:
        msg_key = "lm2.teacher.create_too_long" if err == "too_long" else "lm2.teacher.create_bad_name"
        tg.send_msg(chat_id, _t("vi", msg_key))
        return
    name_key = name.lower()
    if lm2db.class_name_exists(name_key):
        tg.send_msg(chat_id, _t("vi", "lm2.teacher.create_exists"))
        return
    payload = {"name": name, "name_key": name_key, "sheet_name": sheet_name}
    lm2db.set_session(uid, "class_confirm", payload)
    kb = [[_btn(_t("vi", "lm2.btn.confirm"), "tc|create_ok")],
          [_btn(_t("vi", "lm2.btn.cancel"), "tc|create_cancel")]]
    tg.send_msg(chat_id, _t("vi", "lm2.teacher.create_confirm", name=name, sheet_name=sheet_name), keyboard=kb)


def _teacher_create_ok(uid: int, chat_id: int, msg_id: int | None, cb_id: str) -> None:
    session = lm2db.get_session(uid)
    if not session or session.get("state") != "class_confirm":
        tg.answer_cb(cb_id, _t("vi", "lm2.teacher.create_cancelled"), alert=True)
        return
    payload = session.get("payload") or {}
    res = lm2db.rpc("lm2_rpc_create_class", {
        "p_teacher_id": uid, "p_name": payload.get("name"), "p_name_key": payload.get("name_key"),
        "p_sheet_name": payload.get("sheet_name"),
    })
    lm2db.clear_session(uid)
    if not res.get("ok"):
        err = res.get("error") or "error"
        if err == "duplicate_name":
            text = _t("vi", "lm2.teacher.create_exists")
            tg.answer_cb(cb_id, text, alert=True)
        else:
            text = _t("vi", "lm2.teacher.create_failed", error=err)
            tg.answer_cb(cb_id, text, alert=True)
        if msg_id:
            tg.edit_msg(chat_id, msg_id, text, _teacher_home_kb("vi"))
        return
    class_id = int(res["class_id"])
    lm2db.enqueue_outbox(lm2scoring.class_sheet_record_key(class_id), "class_sheet", {"class_id": class_id})
    lm2db.insert_event(
        None, "CLASS_CREATED", class_id=class_id, actor_id=uid,
        meta={"name": payload.get("name"), "sheet_name": payload.get("sheet_name")},
    )
    tg.answer_cb(cb_id, _t("vi", "lm2.teacher.create_done", name=payload.get("name")))
    text = _t("vi", "lm2.teacher.create_done", name=payload.get("name"))
    if msg_id:
        tg.edit_msg(chat_id, msg_id, text, _teacher_home_kb("vi"))
    else:
        tg.send_msg(chat_id, text, keyboard=_teacher_home_kb("vi"))


def _teacher_report(uid: int, chat_id: int, msg_id: int | None, class_id: int, local_date: date) -> None:
    if not lm2db.is_assigned(uid, class_id):
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.not_assigned"), _teacher_home_kb("vi"))
        return
    cls = lm2db.get_class(class_id)
    if not cls:
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.not_assigned"), _teacher_home_kb("vi"))
        return
    if local_date > vn_today():
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.report_date_future"), _teacher_home_kb("vi"))
        return
    data = lm2db.class_report_data(class_id, local_date)
    if not data.get("active_count"):
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.report_empty"), _teacher_home_kb("vi"))
        return
    text = lm2report.teacher_report_text(cls["name"], local_date, data, content.teacher_report_time())
    _show(chat_id, msg_id, text, _teacher_home_kb("vi"))


def _teacher_report_date_menu(uid: int, chat_id: int, msg_id: int | None, class_id: int) -> None:
    if not lm2db.is_assigned(uid, class_id):
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.not_assigned"), _teacher_home_kb("vi"))
        return
    cls = lm2db.get_class(class_id) or {}
    today = vn_today()
    yesterday = today - timedelta(days=1)
    kb = [
        [_btn(_t("vi", "lm2.teacher.report_today"), f"tc|repd|{class_id}|{today.isoformat()}")],
        [_btn(_t("vi", "lm2.teacher.report_yesterday"), f"tc|repd|{class_id}|{yesterday.isoformat()}")],
        [_btn(_t("vi", "lm2.teacher.report_other"), f"tc|rep_other|{class_id}")],
        [_btn(_t("vi", "lm2.btn.home"), "home_t")],
    ]
    _show(chat_id, msg_id, _t("vi", "lm2.teacher.report_pick_date", class_name=cls.get("name") or ""), kb)


def _parse_date_input(text: str) -> date | None:
    value = (text or "").strip()
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", value)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    try:
        return date.fromisoformat(value[:10])
    except Exception:
        return None


def _teacher_students_list(uid: int, chat_id: int, msg_id: int | None, class_id: int) -> None:
    if not lm2db.is_assigned(uid, class_id):
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.not_assigned"), _teacher_home_kb("vi"))
        return
    cls = lm2db.get_class(class_id) or {}
    pairs = lm2db.class_students(class_id)
    if not pairs:
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.no_students"), _teacher_home_kb("vi"))
        return
    lines = [_t("vi", "lm2.teacher.students_title", class_name=cls.get("name") or "", n=len(pairs))]
    kb = []
    for student, _ in pairs:
        name = student.get("display_name") or "—"
        lines.append(f"• {name} — {student.get('cefr_level') or '—'} — {_knot_label(student.get('knot') or '')}")
        label = name if len(name) <= 30 else name[:29] + "…"
        kb.append([_btn(label, f"tc|stu|{class_id}|{student['user_id']}")])
    kb.append([_btn(_t("vi", "lm2.btn.home"), "home_t")])
    _show(chat_id, msg_id, "\n".join(lines), kb)


def _teacher_student_detail(uid: int, chat_id: int, msg_id: int | None, class_id: int, student_id: int) -> None:
    if not lm2db.is_assigned(uid, class_id):
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.not_assigned"), _teacher_home_kb("vi"))
        return
    if student_id not in lm2db.class_student_ids(class_id):
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.student_not_in_class"), _teacher_home_kb("vi"))
        return
    student = lm2db.get_student(student_id)
    if not student:
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.student_not_in_class"), _teacher_home_kb("vi"))
        return
    streak = lm2db.streak_state(student_id)
    badges = lm2db.badges_for(student_id)
    badge_text = ", ".join(str(b.get("badge_name") or "") for b in badges if b.get("badge_name")) or _t("vi", "lm2.streak.no_badges")
    notes = lm2db.recent_notes(student_id, 5)
    if notes:
        note_lines = []
        for n in notes:
            try:
                day_text = lm2scoring.ddmmyyyy(vn_dt(n.get("local_date")).date())
            except Exception:
                day_text = str(n.get("local_date") or "")
            note_lines.append(f"• {day_text}: {str(n.get('text') or '').strip()}")
        notes_text = "\n".join(note_lines)
    else:
        notes_text = _t("vi", "lm2.notes.empty")
    cycle = lm2db.active_cycle(student_id) or lm2db.open_cycle(student_id)
    cycle_text = ""
    if cycle:
        start_d = vn_dt(cycle["start_date"]).date()
        day_no = max(1, min(7, lm2scoring.day_no_for(start_d, _today_for(student))))
        cycle_text = _t("vi", "lm2.teacher.student_cycle", knot=_knot_label(cycle.get("knot") or ""),
                        day=day_no, status=cycle.get("status") or "active")
    text = _t(
        "vi", "lm2.teacher.student_detail",
        name=student.get("display_name") or "—",
        level=student.get("cefr_level") or "—",
        knot=_knot_label(student.get("knot") or ""),
        cur=int(streak.get("current_streak") or 0),
        long=int(streak.get("longest_streak") or 0),
        points=lm2db.points_total(student_id),
        badges=badge_text,
        cycle=cycle_text,
        notes=notes_text,
    )
    _show(chat_id, msg_id, text, _teacher_home_kb("vi"))


def _teacher_move_classes(uid: int, chat_id: int, msg_id: int | None) -> None:
    _teacher_class_picker(uid, chat_id, msg_id, "tc|mv1", "lm2.teacher.move_pick_source")


def _teacher_move_students(uid: int, chat_id: int, msg_id: int | None, from_class_id: int) -> None:
    if not lm2db.is_assigned(uid, from_class_id):
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.not_assigned"), _teacher_home_kb("vi"))
        return
    pairs = lm2db.class_students(from_class_id)
    if not pairs:
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.no_students"), _teacher_home_kb("vi"))
        return
    cls = lm2db.get_class(from_class_id) or {}
    kb = []
    for student, _ in pairs:
        name = student.get("display_name") or "—"
        label = name if len(name) <= 30 else name[:29] + "…"
        kb.append([_btn(label, f"tc|mv2|{from_class_id}|{student['user_id']}")])
    kb.append([_btn(_t("vi", "lm2.btn.home"), "home_t")])
    _show(chat_id, msg_id, _t("vi", "lm2.teacher.move_pick_student", class_name=cls.get("name") or ""), kb)


def _teacher_move_dest(uid: int, chat_id: int, msg_id: int | None, from_class_id: int, student_id: int) -> None:
    if not lm2db.is_assigned(uid, from_class_id) or student_id not in lm2db.class_student_ids(from_class_id):
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.student_not_in_class"), _teacher_home_kb("vi"))
        return
    student = lm2db.get_student(student_id) or {}
    classes = [c for c in lm2db.active_classes() if int(c["id"]) != int(from_class_id)]
    if not classes:
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.no_classes"), _teacher_home_kb("vi"))
        return
    kb = [[_btn(c["name"], f"tc|mv3|{from_class_id}|{student_id}|{c['id']}")] for c in classes]
    kb.append([_btn(_t("vi", "lm2.btn.home"), "home_t")])
    _show(chat_id, msg_id, _t("vi", "lm2.teacher.move_pick_dest", name=student.get("display_name") or "—"), kb)


def _teacher_move_confirm(uid: int, chat_id: int, msg_id: int | None, from_class_id: int,
                          student_id: int, to_class_id: int) -> None:
    if not lm2db.is_assigned(uid, from_class_id) or student_id not in lm2db.class_student_ids(from_class_id):
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.student_not_in_class"), _teacher_home_kb("vi"))
        return
    to_cls = lm2db.get_class(to_class_id)
    if not to_cls or not to_cls.get("active"):
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.move_failed", error="class_not_found"), _teacher_home_kb("vi"))
        return
    if int(from_class_id) == int(to_class_id):
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.move_same_class"), _teacher_home_kb("vi"))
        return
    student = lm2db.get_student(student_id) or {}
    from_cls = lm2db.get_class(from_class_id) or {}
    text = _t("vi", "lm2.teacher.move_confirm", name=student.get("display_name") or "—",
              from_name=from_cls.get("name") or "—", to_name=to_cls.get("name") or "—")
    kb = [
        [_btn(_t("vi", "lm2.btn.confirm"), f"tc|mv4|{from_class_id}|{student_id}|{to_class_id}")],
        [_btn(_t("vi", "lm2.btn.cancel"), "home_t")],
    ]
    _show(chat_id, msg_id, text, kb)


def _teacher_move_do(uid: int, chat_id: int, msg_id: int | None, cb_id: str,
                     from_class_id: int, student_id: int, to_class_id: int) -> None:
    if not lm2db.is_assigned(uid, from_class_id) or student_id not in lm2db.class_student_ids(from_class_id):
        tg.answer_cb(cb_id, _t("vi", "lm2.teacher.student_not_in_class"), alert=True)
        return
    res = lm2db.rpc("lm2_rpc_transfer_student", {
        "p_actor": uid, "p_user_id": student_id, "p_to_class": to_class_id, "p_reason": None,
    })
    if not res.get("ok"):
        err = res.get("error") or "error"
        tg.answer_cb(cb_id, _t("vi", "lm2.teacher.move_failed", error=err), alert=True)
        if msg_id:
            tg.edit_msg(chat_id, msg_id, _t("vi", "lm2.teacher.move_failed", error=err), _teacher_home_kb("vi"))
        return
    event = lm2db.event_by_id(int(res["event_id"])) if res.get("event_id") else None
    student = lm2db.get_student(student_id)
    if event:
        _enqueue_register_log(event, student, res.get("from_name") or "", res.get("to_name") or "",
                              f"teacher:{uid}")
    tg.answer_cb(cb_id, _t("vi", "lm2.teacher.move_done", name=(student or {}).get("display_name") or "—",
                           from_name=res.get("from_name") or "", to_name=res.get("to_name") or ""))
    text = _t("vi", "lm2.teacher.move_done", name=(student or {}).get("display_name") or "—",
              from_name=res.get("from_name") or "", to_name=res.get("to_name") or "")
    if msg_id:
        tg.edit_msg(chat_id, msg_id, text, _teacher_home_kb("vi"))
    else:
        tg.send_msg(chat_id, text, keyboard=_teacher_home_kb("vi"))


def _teacher_board(uid: int, chat_id: int, msg_id: int | None, class_id: int) -> None:
    if not lm2db.is_assigned(uid, class_id):
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.not_assigned"), _teacher_home_kb("vi"))
        return
    cls = lm2db.get_class(class_id) or {}
    pairs = lm2db.class_students(class_id)
    if not pairs:
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.no_students"), _teacher_home_kb("vi"))
        return
    students = [s for s, _ in pairs]
    uids = [int(s["user_id"]) for s in students]
    board = lm2report.class_leaderboard(
        students, lm2db.class_points_totals(uids), lm2db.streak_by_users(uids), lm2db.badges_by_users(uids)
    )
    lines = [_t("vi", "lm2.teacher.class_board_title", class_name=cls.get("name") or "")]
    for item in board:
        badge_text = ", ".join(item["badges"]) or _t("vi", "lm2.streak.no_badges")
        lines.append(_t(
            "vi", "lm2.teacher.board_line", rank=item["rank"], name=item["name"],
            points=item["points"], cur=item["current_streak"], long=item["longest_streak"], badges=badge_text,
        ))
    _show(chat_id, msg_id, "\n".join(lines), _teacher_home_kb("vi"))


def _teacher_settings(uid: int, chat_id: int, msg_id: int | None) -> None:
    text = _t(
        "vi", "lm2.teacher.settings_text",
        reminder=content.default_reminder_time(), report_time=content.teacher_report_time(),
    )
    _show(chat_id, msg_id, text, _teacher_home_kb("vi"))


# ============================================================
# Command routing
# ============================================================

def _cmd_parts(text: str) -> tuple[str, str]:
    body = text.strip()
    if not body.startswith("/"):
        return "", ""
    parts = body.split(maxsplit=1)
    cmd = parts[0].split("@")[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""
    return cmd, rest


def _handle_command(uid: int, chat_id: int, tg_user: dict, text: str) -> None:
    cmd, rest = _cmd_parts(text)
    teacher = lm2db.is_teacher(uid)
    student = lm2db.get_student(uid)
    is_student = bool(student and student.get("onboarding_done"))

    if cmd == "/start":
        _student_entry(uid, chat_id)
        return
    if cmd == "/menu":
        if is_student:
            student_dashboard(uid, chat_id)
        elif teacher:
            _teacher_dashboard(uid, chat_id)
        else:
            _start_onboarding(chat_id, uid)
        return
    if cmd == "/teacher":
        if teacher:
            _teacher_dashboard(uid, chat_id)
        else:
            tg.send_msg(chat_id, _t("vi", "lm2.teacher.no_permission"), keyboard=_home_kb("vi"))
        return
    if cmd == "/help":
        if is_student:
            tg.send_msg(chat_id, _t("vi", "lm2.help.student"), keyboard=_home_kb("vi"))
        elif teacher:
            tg.send_msg(chat_id, _t("vi", "lm2.help.teacher"), keyboard=_teacher_home_kb("vi"))
        else:
            _start_onboarding(chat_id, uid)
        return
    if cmd in ("/today", "/progress", "/streak", "/vocab"):
        if not is_student:
            tg.send_msg(chat_id, _t("vi", "lm2.err.no_student"), keyboard=_home_kb("vi"))
            return
        if cmd == "/today":
            show_today(uid, chat_id)
        elif cmd == "/progress":
            show_progress(uid, chat_id)
        elif cmd == "/streak":
            show_streak(uid, chat_id)
        else:
            _vocab_menu(uid, chat_id)
        return
    if cmd == "/note_prev":
        if not is_student:
            tg.send_msg(chat_id, _t("vi", "lm2.err.no_student"), keyboard=_home_kb("vi"))
            return
        lang = _lang_of(student)
        note_text = (rest or "").strip()
        if not note_text:
            tg.send_msg(chat_id, _t(lang, "lm2.notes.prompt"))
            return
        if len(note_text) > 500:
            tg.send_msg(chat_id, _t(lang, "lm2.notes.too_long"))
            return
        if not lm2db.allow_action(uid, "note", 1):
            tg.send_msg(chat_id, _t(lang, "lm2.err.rate_limited"))
            return
        target = _today_for(student) - timedelta(days=1)
        cycle = lm2db.active_cycle(uid) or lm2db.open_cycle(uid)
        cycle_id = int(cycle["id"]) if cycle else None
        day_no = None
        if cycle:
            n = lm2scoring.day_no_for(vn_dt(cycle["start_date"]).date(), target)
            if 1 <= n <= 7:
                day_no = n
        mem = lm2db.active_membership(uid)
        class_id = int(mem["class_id"]) if mem else None
        lm2db.add_note(uid, target, note_text, cycle_id, day_no, class_id, is_late=True)
        assignment = lm2db.today_assignment(uid, target)
        if assignment:
            lm2db.enqueue_daily_record(int(assignment["class_id"]), uid, target)
        tg.send_msg(chat_id, _t(lang, "lm2.notes.late_saved"), keyboard=_home_kb(lang))
        return
    if cmd == "/nextday":
        if not is_student:
            tg.send_msg(chat_id, _t("vi", "lm2.err.no_student"), keyboard=_home_kb("vi"))
            return
        lang = _lang_of(student)
        if not _is_demo_student(student):
            tg.send_msg(chat_id, _t(lang, "lm2.demo.only"), keyboard=_home_kb(lang))
            return
        old_offset = lm2db.demo_offset(uid)
        old_today = vn_today() + timedelta(days=old_offset)
        lm2db.set_demo_offset(uid, old_offset + 1)
        student = lm2db.get_student(uid) or student
        new_today = _today_for(student)
        old_asg = lm2db.today_assignment(uid, old_today)
        if old_asg and not lm2db.day_status(uid, old_today):
            if lm2db.close_day_unconfirmed(old_asg):
                lm2db.enqueue_daily_record(int(old_asg["class_id"]), uid, old_today)
                _sync_demo_sheets(uid)
        cycle = lm2db.active_cycle(uid)
        if cycle:
            start_d = vn_dt(cycle["start_date"]).date()
            day_no = lm2scoring.day_no_for(start_d, new_today)
            if day_no <= 7:
                assignment = _ensure_assignment(uid, new_today)
                if assignment:
                    text, kb = _daily_message(assignment, lang)
                    tg.send_msg(chat_id, _t(lang, "lm2.demo.advanced", day=day_no) + "\n\n" + text, keyboard=kb)
                else:
                    tg.send_msg(chat_id, _t(lang, "lm2.demo.no_cycle"), keyboard=_home_kb(lang))
                return
            _finalize_demo_cycle(uid, chat_id, student, cycle)
            return
        open_cycle = lm2db.open_cycle(uid)
        if open_cycle and open_cycle.get("status") == "awaiting_next":
            if student.get("next_knot"):
                res = lm2db.rpc("lm2_rpc_start_cycle", {
                    "p_user_id": uid, "p_knot": student["next_knot"],
                    "p_start_date": new_today.isoformat(),
                })
                if res.get("ok"):
                    lm2db.save_student(uid, {"next_knot": None, "knot": student["next_knot"]})
                    assignment = _ensure_assignment(uid, new_today)
                    if assignment:
                        text, kb = _daily_message(assignment, lang)
                        tg.send_msg(chat_id, _t(lang, "lm2.demo.advanced", day=1) + "\n\n" + text, keyboard=kb)
                        return
            tg.send_msg(chat_id, _t(lang, "lm2.daily.awaiting"), keyboard=_awaiting_kb(lang))
            return
        tg.send_msg(chat_id, _t(lang, "lm2.demo.no_cycle"), keyboard=_home_kb(lang))
        return
    if cmd == "/settings":
        if is_student:
            _student_settings(uid, chat_id, None)
        elif teacher:
            _teacher_settings(uid, chat_id, None)
        else:
            _start_onboarding(chat_id, uid)
        return
    if cmd in ("/createclass", "/classes", "/report", "/students", "/move_student"):
        if not teacher:
            tg.send_msg(chat_id, _t("vi", "lm2.teacher.no_permission"), keyboard=_home_kb("vi"))
            return
        if cmd == "/createclass":
            _teacher_create_prompt(uid, chat_id)
        elif cmd == "/classes":
            _teacher_classes_view(uid, chat_id, None)
        elif cmd == "/report":
            _teacher_class_picker(uid, chat_id, None, "tc|rep", "lm2.teacher.report_pick_class")
        elif cmd == "/students":
            _teacher_class_picker(uid, chat_id, None, "tc|stu_list", "lm2.teacher.students_pick_class")
        elif cmd == "/move_student":
            _teacher_move_classes(uid, chat_id, None)
        return
    if cmd == "/skip":
        return
    if is_student:
        tg.send_msg(chat_id, _t("vi", "lm2.err.unknown_command"), keyboard=_home_kb("vi"))
    elif teacher:
        tg.send_msg(chat_id, _t("vi", "lm2.err.unknown_command"), keyboard=_teacher_home_kb("vi"))
    else:
        tg.send_msg(chat_id, _t("vi", "lm2.err.unknown_command"))


# ============================================================
# State text handler
# ============================================================

def _handle_state_text(session: dict, uid: int, chat_id: int, tg_user: dict, text: str) -> None:
    state = session.get("state") or ""
    payload = dict(session.get("payload") or {})
    if state == "ob_name":
        _handle_name_input(uid, chat_id, tg_user, text, payload)
        return
    if state == "ob_reminder_custom":
        parsed = lm2scoring.parse_hhmm(text.strip())
        if parsed is None:
            tg.send_msg(chat_id, _t("vi", "lm2.ob.time_invalid"))
            return
        new_time = f"{parsed // 60:02d}:{parsed % 60:02d}"
        payload["reminder_time"] = new_time
        _show_ob_confirm(chat_id, uid, payload)
        return
    if state == "class_name":
        _teacher_validate_new_class(uid, chat_id, text)
        return
    if state == "note_input":
        if _save_note_from_text(uid, chat_id, text, _lang_of(lm2db.get_student(uid))):
            lm2db.clear_session(uid)
        return
    if state == "vocab_input":
        _vocab_save_input(uid, chat_id, text)
        return
    if state == "reminder_custom":
        student = lm2db.get_student(uid)
        lang = _lang_of(student)
        parsed = lm2scoring.parse_hhmm(text.strip())
        if parsed is None:
            tg.send_msg(chat_id, _t(lang, "lm2.reminder.invalid"))
            return
        new_time = f"{parsed // 60:02d}:{parsed % 60:02d}"
        lm2db.clear_session(uid)
        _set_reminder(uid, chat_id, None, new_time)
        return
    if state == "report_date":
        class_id = int(payload.get("class_id") or 0)
        if not lm2db.is_teacher(uid):
            return
        d = _parse_date_input(text)
        if not d:
            tg.send_msg(chat_id, _t("vi", "lm2.teacher.report_date_invalid"))
            return
        if d > vn_today():
            tg.send_msg(chat_id, _t("vi", "lm2.teacher.report_date_future"))
            return
        lm2db.clear_session(uid)
        _teacher_report(uid, chat_id, None, class_id, d)
        return
    lm2db.clear_session(uid)
    tg.send_msg(chat_id, _t("vi", "lm2.err.unknown_command"))


# ============================================================
# Messages
# ============================================================

def _handle_private_message(msg: dict, tg_user: dict) -> None:
    uid = int(tg_user["id"])
    chat_id = int(msg["chat"]["id"])
    text = msg.get("text")
    if not text:
        student = lm2db.get_student(uid)
        if student and student.get("onboarding_done"):
            tg.send_msg(chat_id, _t(_lang_of(student), "lm2.media.hint"))
        return
    if text.startswith("/"):
        session = lm2db.get_session(uid)
        if session:
            cmd, _ = _cmd_parts(text)
            if cmd in ("/start", "/menu", "/settings", "/help", "/teacher"):
                lm2db.clear_session(uid)
            elif cmd == "/skip" and session.get("state") == "ob_name":
                payload = dict(session.get("payload") or {})
                payload["display_name"] = _tg_display_name(tg_user)
                _ask_class(chat_id, uid, payload)
                return
        _handle_command(uid, chat_id, tg_user, text)
        return
    session = lm2db.get_session(uid)
    if session:
        _handle_state_text(session, uid, chat_id, tg_user, text)
        return
    student = lm2db.get_student(uid)
    if student and student.get("onboarding_done"):
        _save_note_from_text(uid, chat_id, text, _lang_of(student))
        return
    if lm2db.is_teacher(uid):
        tg.send_msg(chat_id, _t("vi", "lm2.err.unknown_command"), keyboard=_teacher_home_kb("vi"))
        return
    _start_onboarding(chat_id, uid)


# ============================================================
# Callbacks
# ============================================================

def _onboarding_callback(uid: int, chat_id: int, msg_id: int | None, cb_id: str, tg_user: dict, parts: list) -> None:
    action = parts[1] if len(parts) > 1 else ""
    session = lm2db.get_session(uid)
    if action == "agree":
        lm2db.set_session(uid, "ob_name", {})
        tg.answer_cb(cb_id, "")
        _ask_name(chat_id, msg_id)
        return
    if not session:
        tg.answer_cb(cb_id, _t("vi", "lm2.ob.expired"), alert=True)
        return
    state = session.get("state") or ""
    payload = dict(session.get("payload") or {})
    if action == "cancel":
        lm2db.clear_session(uid)
        tg.answer_cb(cb_id, "")
        _show(chat_id, msg_id, _t("vi", "lm2.ob.cancelled"), _home_kb("vi"))
        return
    if action == "skip_name" and state == "ob_name":
        payload["display_name"] = _tg_display_name(tg_user)
        tg.answer_cb(cb_id, "")
        _ask_class(chat_id, uid, payload, msg_id)
        return
    if action == "class" and state == "ob_class" and len(parts) >= 3:
        cls = lm2db.get_class(int(parts[2]))
        if not cls or not cls.get("active"):
            tg.answer_cb(cb_id, _t("vi", "lm2.ob.no_class"), alert=True)
            return
        payload["class_id"] = int(cls["id"])
        payload["class_name"] = cls["name"]
        tg.answer_cb(cb_id, "")
        _ask_level(chat_id, uid, payload, msg_id)
        return
    if action == "level" and state == "ob_level" and len(parts) >= 3:
        level = parts[2]
        if level not in content.cefr_levels():
            tg.answer_cb(cb_id, _t("vi", "lm2.ob.level"), alert=True)
            return
        payload["cefr_level"] = level
        tg.answer_cb(cb_id, "")
        _ask_knot(chat_id, uid, payload, msg_id)
        return
    if action == "knot" and state == "ob_knot" and len(parts) >= 3:
        knot = parts[2]
        if knot not in content.knot_keys():
            tg.answer_cb(cb_id, _t("vi", "lm2.ob.knot"), alert=True)
            return
        payload["knot"] = knot
        tg.answer_cb(cb_id, "")
        _ask_time(chat_id, uid, payload, msg_id)
        return
    if action == "time" and state == "ob_time" and len(parts) >= 3:
        if lm2scoring.parse_hhmm(parts[2]) is None:
            tg.answer_cb(cb_id, _t("vi", "lm2.ob.time_invalid"), alert=True)
            return
        payload["reminder_time"] = parts[2]
        tg.answer_cb(cb_id, "")
        _show_ob_confirm(chat_id, uid, payload, msg_id)
        return
    if action == "time_custom" and state == "ob_time":
        tg.answer_cb(cb_id, "")
        lm2db.set_session(uid, "ob_reminder_custom", payload)
        _send(chat_id, _t("vi", "lm2.ob.time_custom_prompt"), force_reply=True, placeholder="09:30")
        return
    if action == "confirm" and state == "ob_confirm":
        tl_ok = payload.get("class_id") and payload.get("cefr_level") and payload.get("knot")
        if not tl_ok:
            tg.answer_cb(cb_id, _t("vi", "lm2.ob.expired"), alert=True)
            return
        tg.answer_cb(cb_id, "")
        _finish_onboarding(uid, chat_id, tg_user, payload, msg_id)
        return
    tg.answer_cb(cb_id, _t("vi", "lm2.ob.expired"), alert=True)


def _student_callback(uid: int, chat_id: int, msg_id: int | None, cb_id: str, parts: list) -> None:
    head = parts[0]
    student = lm2db.get_student(uid)
    if not student or not student.get("onboarding_done"):
        tg.answer_cb(cb_id, _t("vi", "lm2.err.no_student"), alert=True)
        return
    lang = _lang_of(student)
    if head == "today":
        tg.answer_cb(cb_id, "")
        show_today(uid, chat_id, msg_id)
        return
    if head == "tick_open":
        tg.answer_cb(cb_id, "")
        show_tick(uid, chat_id, _today_for(student), msg_id)
        return
    if head == "progress":
        tg.answer_cb(cb_id, "")
        show_progress(uid, chat_id, msg_id)
        return
    if head == "streak":
        tg.answer_cb(cb_id, "")
        show_streak(uid, chat_id, msg_id)
        return
    if head == "vocab":
        tg.answer_cb(cb_id, "")
        _vocab_menu(uid, chat_id, msg_id)
        return
    if head == "notes":
        tg.answer_cb(cb_id, "")
        show_notes(uid, chat_id, msg_id)
        return
    if head == "note_new":
        tg.answer_cb(cb_id, "")
        lm2db.set_session(uid, "note_input", {})
        _send(chat_id, _t(lang, "lm2.notes.prompt"), force_reply=True)
        return
    if head == "reminder":
        tg.answer_cb(cb_id, "")
        _reminder_menu(uid, chat_id, msg_id)
        return
    if head == "reminder_set" and len(parts) >= 2:
        tg.answer_cb(cb_id, "")
        _set_reminder(uid, chat_id, msg_id, parts[1])
        return
    if head == "reminder_custom":
        tg.answer_cb(cb_id, "")
        lm2db.set_session(uid, "reminder_custom", {})
        _send(chat_id, _t(lang, "lm2.reminder.prompt"), force_reply=True, placeholder="09:30")
        return
    if head == "knot":
        tg.answer_cb(cb_id, "")
        _knot_menu(uid, chat_id, msg_id)
        return
    if head == "knot_set" and len(parts) >= 2:
        tg.answer_cb(cb_id, "")
        _set_next_knot(uid, chat_id, msg_id, parts[1])
        return
    if head == "level":
        tg.answer_cb(cb_id, "")
        _level_menu(uid, chat_id, msg_id)
        return
    if head == "level_set" and len(parts) >= 2:
        tg.answer_cb(cb_id, "")
        _set_level(uid, chat_id, msg_id, parts[1])
        return
    if head == "settings":
        tg.answer_cb(cb_id, "")
        _student_settings(uid, chat_id, msg_id)
        return
    if head == "help":
        tg.answer_cb(cb_id, "")
        _show(chat_id, msg_id, _t(lang, "lm2.help.student"), _home_kb(lang))
        return
    if head == "tick" and len(parts) >= 2:
        d = _parse_date_input(parts[1])
        if not d or d != _today_for(student):
            tg.answer_cb(cb_id, _t(lang, "lm2.tick.date_closed"), alert=True)
            return
        tg.answer_cb(cb_id, "")
        show_tick(uid, chat_id, d, msg_id)
        return
    if head == "t" and len(parts) >= 3:
        d = _parse_date_input(parts[1])
        if not d:
            tg.answer_cb(cb_id, _t(lang, "lm2.tick.date_closed"), alert=True)
            return
        _toggle_tick_callback(uid, chat_id, msg_id, cb_id, d, parts[2])
        return
    if head == "c" and len(parts) >= 2:
        d = _parse_date_input(parts[1])
        if not d:
            tg.answer_cb(cb_id, _t(lang, "lm2.tick.date_closed"), alert=True)
            return
        _confirm_day_callback(uid, chat_id, msg_id, cb_id, d)
        return
    if head == "r" and len(parts) >= 2:
        d = _parse_date_input(parts[1])
        if not d:
            tg.answer_cb(cb_id, _t(lang, "lm2.tick.date_closed"), alert=True)
            return
        _rest_day_callback(uid, chat_id, msg_id, cb_id, d)
        return
    if head == "d" and len(parts) >= 3:
        d = _parse_date_input(parts[1])
        if not d:
            tg.answer_cb(cb_id, _t(lang, "lm2.tick.date_closed"), alert=True)
            return
        tg.answer_cb(cb_id, "")
        _task_detail_callback(uid, chat_id, d, parts[2])
        return
    if head == "v":
        action = parts[1] if len(parts) > 1 else ""
        if action == "sugg" and len(parts) >= 3:
            tg.answer_cb(cb_id, "")
            _vocab_suggestions(uid, chat_id, msg_id, int(parts[2]))
            return
        if action == "add" and len(parts) >= 3:
            _vocab_add(uid, chat_id, cb_id, int(parts[2]))
            return
        if action == "input":
            tg.answer_cb(cb_id, "")
            lm2db.set_session(uid, "vocab_input", {})
            _send(chat_id, _t(lang, "lm2.vocab.input_prompt"), force_reply=True, placeholder="word")
            return
        if action == "list":
            tg.answer_cb(cb_id, "")
            _vocab_list(uid, chat_id, msg_id)
            return
        if action == "rev" and len(parts) >= 3:
            _vocab_review(uid, chat_id, cb_id, int(parts[2]))
            return
        if action == "quiz":
            tg.answer_cb(cb_id, "")
            _vocab_quiz_start(uid, chat_id, msg_id)
            return
        if action == "ans" and len(parts) >= 3:
            _vocab_quiz_answer(uid, chat_id, msg_id, cb_id, int(parts[2]))
            return
    tg.answer_cb(cb_id, _t(lang, "lm2.err.callback_invalid"), alert=True)


def _teacher_callback(uid: int, chat_id: int, msg_id: int | None, cb_id: str, parts: list) -> None:
    if not lm2db.is_teacher(uid):
        tg.answer_cb(cb_id, _t("vi", "lm2.teacher.no_permission"), alert=True)
        return
    action = parts[1] if len(parts) > 1 else ""
    if action == "classes":
        tg.answer_cb(cb_id, "")
        _teacher_classes_view(uid, chat_id, msg_id)
        return
    if action == "help":
        tg.answer_cb(cb_id, "")
        _show(chat_id, msg_id, _t("vi", "lm2.help.teacher"), _teacher_home_kb("vi"))
        return
    if action == "create":
        tg.answer_cb(cb_id, "")
        _teacher_create_prompt(uid, chat_id)
        return
    if action == "create_ok":
        _teacher_create_ok(uid, chat_id, msg_id, cb_id)
        return
    if action == "create_cancel":
        lm2db.clear_session(uid)
        tg.answer_cb(cb_id, "")
        _show(chat_id, msg_id, _t("vi", "lm2.teacher.create_cancelled"), _teacher_home_kb("vi"))
        return
    if action == "settings":
        tg.answer_cb(cb_id, "")
        _teacher_settings(uid, chat_id, msg_id)
        return
    if action == "report_today":
        tg.answer_cb(cb_id, "")
        _teacher_class_picker(uid, chat_id, msg_id, "tc|rep_today", "lm2.teacher.report_pick_class")
        return
    if action == "report_date":
        tg.answer_cb(cb_id, "")
        _teacher_class_picker(uid, chat_id, msg_id, "tc|rep", "lm2.teacher.report_pick_class")
        return
    if action == "rep" and len(parts) >= 3:
        tg.answer_cb(cb_id, "")
        _teacher_report_date_menu(uid, chat_id, msg_id, int(parts[2]))
        return
    if action == "rep_today" and len(parts) >= 3:
        tg.answer_cb(cb_id, "")
        _teacher_report(uid, chat_id, msg_id, int(parts[2]), vn_today())
        return
    if action == "repd" and len(parts) >= 4:
        d = _parse_date_input(parts[3])
        if not d:
            tg.answer_cb(cb_id, _t("vi", "lm2.teacher.report_date_invalid"), alert=True)
            return
        tg.answer_cb(cb_id, "")
        _teacher_report(uid, chat_id, msg_id, int(parts[2]), d)
        return
    if action == "rep_other" and len(parts) >= 3:
        tg.answer_cb(cb_id, "")
        lm2db.set_session(uid, "report_date", {"class_id": int(parts[2])})
        _send(chat_id, _t("vi", "lm2.teacher.report_date_prompt"), force_reply=True, placeholder="2026-12-24")
        return
    if action == "students":
        tg.answer_cb(cb_id, "")
        _teacher_class_picker(uid, chat_id, msg_id, "tc|stu_list", "lm2.teacher.students_pick_class")
        return
    if action == "stu_list" and len(parts) >= 3:
        tg.answer_cb(cb_id, "")
        _teacher_students_list(uid, chat_id, msg_id, int(parts[2]))
        return
    if action == "stu" and len(parts) >= 4:
        tg.answer_cb(cb_id, "")
        _teacher_student_detail(uid, chat_id, msg_id, int(parts[2]), int(parts[3]))
        return
    if action == "move":
        tg.answer_cb(cb_id, "")
        _teacher_move_classes(uid, chat_id, msg_id)
        return
    if action == "mv1" and len(parts) >= 3:
        tg.answer_cb(cb_id, "")
        _teacher_move_students(uid, chat_id, msg_id, int(parts[2]))
        return
    if action == "mv2" and len(parts) >= 4:
        tg.answer_cb(cb_id, "")
        _teacher_move_dest(uid, chat_id, msg_id, int(parts[2]), int(parts[3]))
        return
    if action == "mv3" and len(parts) >= 5:
        tg.answer_cb(cb_id, "")
        _teacher_move_confirm(uid, chat_id, msg_id, int(parts[2]), int(parts[3]), int(parts[4]))
        return
    if action == "mv4" and len(parts) >= 5:
        _teacher_move_do(uid, chat_id, msg_id, cb_id, int(parts[2]), int(parts[3]), int(parts[4]))
        return
    if action == "streak":
        tg.answer_cb(cb_id, "")
        _teacher_class_picker(uid, chat_id, msg_id, "tc|board", "lm2.teacher.streak_pick_class")
        return
    if action == "board" and len(parts) >= 3:
        tg.answer_cb(cb_id, "")
        _teacher_board(uid, chat_id, msg_id, int(parts[2]))
        return
    tg.answer_cb(cb_id, _t("vi", "lm2.err.callback_invalid"), alert=True)


def _handle_callback(cb: dict) -> None:
    cb_id = cb.get("id")
    uid = int((cb.get("from") or {}).get("id") or 0)
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    chat_id = int(chat.get("id") or 0)
    msg_id = msg.get("message_id")
    data = cb.get("data") or ""
    tg_user = cb.get("from") or {}
    if chat_id != uid:
        tg.answer_cb(cb_id, _t("vi", "lm2.err.callback_invalid"), alert=True)
        return
    parts = data.split("|")
    head = parts[0] if parts else ""
    try:
        if head in ("home_s", "student_open"):
            tg.answer_cb(cb_id, "")
            _student_entry(uid, chat_id, msg_id)
            return
        if head == "home_t":
            if not lm2db.is_teacher(uid):
                tg.answer_cb(cb_id, _t("vi", "lm2.teacher.no_permission"), alert=True)
                return
            tg.answer_cb(cb_id, "")
            _teacher_dashboard(uid, chat_id, msg_id)
            return
        if head == "teacher_open":
            if not lm2db.is_teacher(uid):
                tg.answer_cb(cb_id, _t("vi", "lm2.teacher.no_permission"), alert=True)
                return
            tg.answer_cb(cb_id, "")
            _teacher_dashboard(uid, chat_id, msg_id)
            return
        if head == "home":
            tg.answer_cb(cb_id, "")
            student = lm2db.get_student(uid)
            if student and student.get("onboarding_done"):
                student_dashboard(uid, chat_id, msg_id)
            elif lm2db.is_teacher(uid):
                _teacher_dashboard(uid, chat_id, msg_id)
            else:
                _student_entry(uid, chat_id, msg_id)
            return
        if head == "ob":
            _onboarding_callback(uid, chat_id, msg_id, cb_id, tg_user, parts)
            return
        if head == "tc":
            _teacher_callback(uid, chat_id, msg_id, cb_id, parts)
            return
        if head == "nk" and len(parts) >= 2:
            _day7_choose(uid, chat_id, msg_id, cb_id, parts[1])
            return
        _student_callback(uid, chat_id, msg_id, cb_id, parts)
    except Exception as exc:
        log_event("lm2_callback_error", data=data[:80], user_id=uid, error=str(exc))
        tg.answer_cb(cb_id, _t("vi", "lm2.err.generic"), alert=True)


# ============================================================
# Entry
# ============================================================

def handle_update(update: dict) -> None:
    if "callback_query" in update:
        _handle_callback(update["callback_query"])
        return
    msg = update.get("message")
    if not msg:
        return
    chat = msg.get("chat") or {}
    if chat.get("type") != "private":
        return
    tg_user = msg.get("from") or {}
    if not tg_user.get("id"):
        return
    try:
        _handle_private_message(msg, tg_user)
    except Exception as exc:
        log_event("lm2_message_error", user_id=tg_user.get("id"), error=str(exc))
