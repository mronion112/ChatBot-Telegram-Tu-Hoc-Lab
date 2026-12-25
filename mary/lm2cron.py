"""Cron Little Mary v2 — idempotent, catch-up, timezone Asia/Ho_Chi_Minh."""
import time
from datetime import timedelta

from . import content, lm2bot, lm2db, lm2report, lm2scoring, lm2sheets, tg
from .core import log_event, utc_iso, vn_dt, vn_today
from .db import sb_select_all, sb_upsert

TIME_BUDGET_SECONDS = 45


def _close_past_days(today, deadline) -> dict:
    start = (today - timedelta(days=8)).isoformat()
    end = today.isoformat()
    assignments = sb_select_all(
        "lm2_daily_assignments",
        {"and": f"(local_date.gte.{start},local_date.lt.{end})", "order": "local_date.asc"},
    )
    existing_rows = sb_select_all(
        "lm2_daily_status",
        {"and": f"(local_date.gte.{start},local_date.lt.{end})", "select": "user_id,local_date"},
    )
    existing = {(int(r["user_id"]), str(r["local_date"])[:10]) for r in existing_rows}
    candidates = []
    for a in assignments:
        if (int(a["user_id"]), str(a["local_date"])[:10]) in existing:
            continue
        candidates.append({
            "user_id": int(a["user_id"]),
            "local_date": a["local_date"],
            "assignment_id": int(a["id"]),
            "class_id": int(a["class_id"]),
            "cycle_id": int(a["cycle_id"]),
            "day_no": int(a["day_no"]),
            "status": "UNCONFIRMED",
            "completed_count": 0,
            "confirmed_at": None,
            "points_awarded": 0,
        })
    inserted: list[dict] = []
    for i in range(0, len(candidates), 100):
        if deadline and time.monotonic() > deadline:
            break
        chunk = candidates[i:i + 100]
        rows = sb_upsert("lm2_daily_status", chunk, "user_id,local_date", ignore=True)
        inserted.extend(rows)
    for row in inserted:
        lm2db.enqueue_daily_record(int(row["class_id"]), int(row["user_id"]), row["local_date"])
    return {"assignments": len(assignments), "new_unconfirmed": len(inserted)}


def _send_reminders(today, now_dt, deadline) -> dict:
    now_min = lm2scoring.minutes_since_midnight(now_dt)
    sent = failed = 0
    students = lm2db.active_students()
    for student in students:
        if deadline and time.monotonic() > deadline:
            break
        uid = int(student["user_id"])
        if student.get("is_mock"):
            continue
        if lm2db.is_demo_student(uid):
            continue
        rtime = student.get("reminder_time") or content.default_reminder_time()
        rmin = lm2scoring.parse_hhmm(rtime)
        if rmin is None or now_min < rmin:
            continue
        if not lm2db.active_cycle(uid):
            continue
        assignment = lm2db.ensure_daily_assignment(student, today)
        if not assignment:
            continue
        status = lm2db.day_status(uid, today)
        if status and status.get("status") in ("COMPLETED", "REST_DAY"):
            lm2db.claim_job(f"lm2:remind:{uid}:{today.isoformat()}")
            continue
        if not lm2db.claim_job(f"lm2:remind:{uid}:{today.isoformat()}"):
            continue
        text, kb = lm2bot._daily_message(assignment, student.get("lang") or "vi")
        result = tg.send_msg(uid, text, keyboard=kb)
        if result:
            lm2db.mark_assignment_sent(int(assignment["id"]))
            sent += 1
        else:
            failed += 1
            log_event("lm2_remind_send_failed", user_id=uid, local_date=today.isoformat())
    return {"sent": sent, "failed": failed}


def _day7_summaries(today, deadline) -> dict:
    cycles = sb_select_all("lm2_cycles", {"status": "eq.active", "order": "id.asc"})
    count = 0
    auto = 0
    for cycle in cycles:
        if deadline and time.monotonic() > deadline:
            break
        uid = int(cycle["user_id"])
        student = lm2db.get_student(uid)
        if not student or not student.get("active") or not student.get("onboarding_done"):
            continue
        if lm2db.is_demo_student(uid):
            continue
        start_d = vn_dt(cycle["start_date"]).date()
        end_d = start_d + timedelta(days=6)
        if end_d >= today:
            continue
        if not lm2db.claim_job(f"lm2:daysummary:{uid}:{cycle['id']}"):
            continue
        statuses = lm2db.cycle_statuses(int(cycle["id"]))
        total_points = lm2db.points_total(uid)
        streak = lm2db.streak_state(uid)
        badges = lm2db.badges_for(uid)
        lm2db.patch_cycle(int(cycle["id"]), {"status": "awaiting_next", "summary_sent_at": utc_iso()})
        next_knot = student.get("next_knot")
        next_start = None
        chosen = False
        if next_knot:
            candidate_start = max(today, start_d + timedelta(days=7))
            res = lm2db.rpc("lm2_rpc_start_cycle", {
                "p_user_id": uid, "p_knot": next_knot, "p_start_date": candidate_start.isoformat(),
            })
            if res.get("ok"):
                next_start = candidate_start
                chosen = True
                auto += 1
                lm2db.save_student(uid, {"next_knot": None, "knot": next_knot})
            else:
                log_event("lm2_auto_next_cycle_failed", user_id=uid, result=res)
                next_knot = None
        text = lm2report.day7_summary_text(
            student, cycle, statuses, total_points, streak, badges,
            with_choice=not chosen, next_knot=next_knot, next_start=next_start,
        )
        kb = None if chosen else lm2bot._awaiting_kb(student.get("lang") or "vi")
        if not student.get("is_mock"):
            sent = tg.send_msg(uid, text, keyboard=kb)
            if not sent:
                log_event("lm2_day7_send_failed", user_id=uid, cycle_id=cycle["id"])
        count += 1
    return {"summaries": count, "auto_next": auto}


def _award_badges(deadline) -> dict:
    rows = sb_select_all("lm2_streak_state", {"current_streak": "gte.3", "order": "user_id.asc"})
    uids = [int(r["user_id"]) for r in rows]
    students = lm2db.students_by_ids(uids)
    existing_badges = lm2db.badges_by_users(uids)
    milestones = content.badge_milestones()
    awarded = 0
    for row in rows:
        if deadline and time.monotonic() > deadline:
            break
        uid = int(row["user_id"])
        student = students.get(uid)
        if not student or not student.get("active"):
            continue
        if lm2db.is_demo_student(uid):
            continue
        cur = int(row.get("current_streak") or 0)
        have = {int(b.get("milestone_days") or 0) for b in existing_badges.get(uid, [])}
        missing = [m["days"] for m in milestones if int(m["days"]) <= cur and int(m["days"]) not in have]
        if not missing:
            continue
        newly = lm2db.award_milestones(uid, cur)
        for item in newly:
            awarded += 1
            if student.get("is_mock"):
                continue
            key = f"lm2:badge:{uid}:{item['milestone_days']}"
            if lm2db.claim_job(key):
                sent = tg.send_msg(
                    uid,
                    lm2bot._t(student.get("lang") or "vi", "lm2.badge.congrats",
                              name=item["badge_name"], days=item["milestone_days"]),
                )
                if not sent:
                    log_event("lm2_badge_send_failed", user_id=uid, days=item["milestone_days"])
    return {"awarded": awarded}


def _teacher_reports(today, now_dt, deadline) -> dict:
    report_time = content.teacher_report_time()
    report_min = lm2scoring.parse_hhmm(report_time) or (21 * 60)
    now_min = lm2scoring.minutes_since_midnight(now_dt)
    target = today if now_min >= report_min else (today - timedelta(days=1))
    sent = failed = skipped = 0
    for cls in lm2db.active_classes():
        if deadline and time.monotonic() > deadline:
            break
        if lm2db.is_demo_class(cls):
            continue
        teachers = lm2db.class_teachers(int(cls["id"]))
        for teacher in teachers:
            if deadline and time.monotonic() > deadline:
                break
            tid = int(teacher["user_id"])
            if teacher.get("is_mock"):
                skipped += 1
                continue
            if not teacher.get("active"):
                continue
            if not lm2db.claim_job(f"lm2:report:{cls['id']}:{target.isoformat()}:{tid}"):
                continue
            data = lm2db.class_report_data(int(cls["id"]), target)
            text = lm2report.teacher_report_text(cls["name"], target, data, report_time)
            result = tg.send_msg(tid, text)
            lm2db.upsert_report_log(int(cls["id"]), target, tid)
            if result:
                sent += 1
            else:
                failed += 1
                log_event("lm2_teacher_report_send_failed", class_id=cls["id"], teacher_id=tid, date=target.isoformat())
    return {"target_date": target.isoformat(), "sent": sent, "failed": failed, "skipped_mock": skipped}


def _dashboard_refresh(today, now_dt) -> dict:
    if not lm2sheets.is_configured():
        return {"skipped": True}
    bucket = f"{today.isoformat()}:{now_dt.hour:02d}:{(now_dt.minute // 30) * 30:02d}"
    if not lm2db.claim_job(f"lm2:dashboard:{bucket}"):
        return {"skipped": True, "reason": "throttled"}
    return lm2sheets.refresh_dashboard()


def run_cron() -> dict:
    started = time.monotonic()
    deadline = started + TIME_BUDGET_SECONDS
    now_dt = vn_dt()
    today = now_dt.date()
    results: dict = {"date": today.isoformat()}
    steps = [
        ("close_past_days", lambda: _close_past_days(today, deadline)),
        ("reminders", lambda: _send_reminders(today, now_dt, deadline)),
        ("day7", lambda: _day7_summaries(today, deadline)),
        ("badges", lambda: _award_badges(deadline)),
        ("teacher_reports", lambda: _teacher_reports(today, now_dt, deadline)),
        ("sheets_outbox", lambda: lm2sheets.process_outbox(limit=200, deadline_monotonic=deadline)),
        ("dashboard", lambda: _dashboard_refresh(today, now_dt)),
    ]
    for name, fn in steps:
        if time.monotonic() > deadline:
            results[name] = {"skipped": True, "reason": "time_budget"}
            continue
        try:
            results[name] = fn()
        except Exception as exc:
            log_event("lm2_cron_step_error", step=name, error=str(exc))
            results[name] = {"error": str(exc)[:300]}
    results["elapsed_ms"] = int((time.monotonic() - started) * 1000)
    return results
