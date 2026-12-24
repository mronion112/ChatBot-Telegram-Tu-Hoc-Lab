"""Format bao cao / hang sheet thuan (deterministic, test duoc khong can DB)."""
from datetime import timedelta

from . import content
from .core import vn_dt, vn_today
from .lm2scoring import (
    competition_ranks,
    ddmmyyyy,
    fmt_vn_datetime,
    register_record_key,
    sheet_record_key,
    status_label,
)

CLASS_SHEET_HEADERS = [
    "Ngày", "Học viên", "Telegram ID", "Username", "Trình độ", "Chu kỳ", "Day",
    "Nút thắt", "Nhiệm vụ 1", "Nhiệm vụ 2", "Nhiệm vụ 3", "Số task hoàn thành",
    "Trạng thái ngày", "Thời gian xác nhận", "Điểm ngày", "Streak hiện tại",
    "Streak cao nhất", "Từ vựng đã chọn", "Comment học viên", "Cập nhật lúc",
    "Record Key",
]

REGISTER_LOG_HEADERS = [
    "Thời gian (GMT+7)", "Event", "Tên hiển thị", "Telegram ID", "Username",
    "Lớp cũ", "Lớp mới/Lớp hiện tại", "CEFR level", "Nút thắt", "Giờ nhắc",
    "Người thực hiện", "Record Key",
]


def _dt_str(value) -> str:
    if not value:
        return ""
    try:
        return fmt_vn_datetime(vn_dt(value))
    except Exception:
        return str(value)[:16]


def _username(student: dict) -> str:
    u = (student.get("username") or "").strip()
    return u if not u or u.startswith("@") else f"@{u}"


def register_log_row(event: dict, student: dict | None, old_class_name: str = "",
                     new_class_name: str = "", actor_label: str = "") -> list:
    student = student or {}
    event_kind = str(event.get("event") or "")
    cefr = event.get("cefr_level") or student.get("cefr_level") or ""
    knot_key = event.get("knot") or student.get("knot") or ""
    reminder = event.get("reminder_time") or student.get("reminder_time") or ""
    return [
        _dt_str(event.get("created_at")),
        event_kind,
        student.get("display_name") or "",
        str(student.get("user_id") or event.get("user_id") or ""),
        _username(student),
        old_class_name or "",
        new_class_name or "",
        cefr,
        content.knot_name(knot_key) if knot_key else "",
        reminder,
        actor_label or "",
        register_record_key(int(event.get("id") or 0)),
    ]


def daily_sheet_row(assignment: dict, status_row: dict | None, completed_ids: set[str],
                    student: dict, streak_row: dict | None, vocab_rows: list[dict],
                    note_rows: list[dict], updated_at) -> list:
    snapshot = assignment.get("tasks_snapshot") or {}
    tasks = sorted(snapshot.get("tasks") or [], key=lambda t: int(t.get("order") or 0))
    task_cells = []
    for idx in range(3):
        if idx < len(tasks):
            task = tasks[idx]
            mark = "☑" if task.get("id") in completed_ids else "□"
            task_cells.append(f"{mark} {task.get('title', '')}")
        else:
            task_cells.append("")
    status = (status_row or {}).get("status") or "UNCONFIRMED"
    if status == "COMPLETED":
        completed_count = int((status_row or {}).get("completed_count") or len(completed_ids))
    else:
        completed_count = 0
    local_date = assignment.get("local_date")
    date_text = ddmmyyyy(vn_dt(local_date).date()) if local_date else ""
    class_id = assignment.get("class_id")
    user_id = assignment.get("user_id") or student.get("user_id")
    record_key = sheet_record_key(int(class_id), int(user_id), str(local_date)[:10])
    confirmed_at = _dt_str((status_row or {}).get("confirmed_at"))
    points = int((status_row or {}).get("points_awarded") or 0)
    streak = streak_row or {}
    vocab_text = ", ".join(str(v.get("word_text") or "") for v in vocab_rows if v.get("word_text"))
    notes_text = " | ".join(str(n.get("text") or "").strip() for n in note_rows if str(n.get("text") or "").strip())
    return [
        date_text,
        student.get("display_name") or "",
        str(user_id if user_id is not None else ""),
        _username(student),
        student.get("cefr_level") or "",
        str(assignment.get("cycle_id") or ""),
        str(assignment.get("day_no") or ""),
        content.knot_name(assignment.get("knot") or ""),
        task_cells[0],
        task_cells[1],
        task_cells[2],
        str(completed_count),
        status_label(status),
        confirmed_at,
        str(points),
        str(int(streak.get("current_streak") or 0)),
        str(int(streak.get("longest_streak") or 0)),
        vocab_text,
        notes_text,
        _dt_str(updated_at),
        record_key,
    ]


def teacher_report_text(class_name: str, local_date, data: dict, report_time: str = "") -> str:
    lines = [
        f"📊 Báo cáo lớp {class_name}",
        f"📅 Ngày {ddmmyyyy(local_date)}" + (f" · gửi lúc {report_time}" if report_time else ""),
        "",
        f"👥 Học viên đang active: {data.get('active_count', 0)}",
        f"✅ Hoàn thành ít nhất 1 việc: {data.get('completed', 0)}",
        f"🌙 Nghỉ có xác nhận: {data.get('rest', 0)}",
        f"⚪ Chưa phản hồi: {data.get('unconfirmed', 0)}",
        f"📈 Tỷ lệ hoàn thành: {data.get('rate', 0.0)}%",
        "",
        "👤 Danh sách học viên:",
    ]
    for idx, row in enumerate(data.get("students", []), 1):
        badges = ", ".join(row.get("badges") or [])
        line = (
            f"{idx}. {row.get('name', '')} — {row.get('completed_count', 0)}/3 việc"
            f" — {status_label(row.get('status'))}"
            f" — Streak: {row.get('current_streak', 0)} (cao nhất {row.get('longest_streak', 0)})"
        )
        if badges:
            line += f" — 🏅 {badges}"
        lines.append(line)
        notes = [str(n).strip() for n in (row.get("notes") or []) if str(n).strip()]
        if notes:
            lines.append("   📝 " + " | ".join(notes))
    notable = data.get("notable_streak") or []
    if notable:
        lines.append("")
        lines.append("🏆 Streak nổi bật:")
        for item in notable:
            lines.append(f"• {item}")
    sync = data.get("sheet_sync_status")
    if sync:
        lines.append("")
        lines.append(f"🔄 Đồng bộ Google Sheets: {sync}")
    return "\n".join(lines)


def day7_summary_text(student: dict, cycle: dict, statuses: list[dict], total_points: int,
                      streak: dict, badges: list[dict], with_choice: bool = True,
                      next_knot: str | None = None, next_start=None) -> str:
    active_days = sum(1 for s in statuses if s.get("status") == "COMPLETED")
    tasks_done = sum(int(s.get("completed_count") or 0) for s in statuses if s.get("status") == "COMPLETED")
    start = cycle.get("start_date")
    try:
        start_d = vn_dt(start).date()
        end_d = start_d + timedelta(days=6)
        period = f"{ddmmyyyy(start_d)} → {ddmmyyyy(end_d)}"
    except Exception:
        period = str(start or "")
    badge_names = ", ".join(str(b.get("badge_name") or "") for b in badges if b.get("badge_name"))
    lines = [
        "🎉 Tổng kết chu kỳ 7 ngày",
        f"Chào {student.get('display_name') or 'bạn'}!",
        f"🎯 Nút thắt: {content.knot_name(cycle.get('knot') or '')}",
        f"🗓️ {period}",
        "",
        f"• Số ngày hoạt động: {active_days}/7",
        f"• Số việc đã hoàn thành: {tasks_done}",
        f"• Tổng điểm: {total_points}",
        f"• Streak hiện tại: {int(streak.get('current_streak') or 0)} · Cao nhất: {int(streak.get('longest_streak') or 0)}",
    ]
    if badge_names:
        lines.append(f"• Danh hiệu: {badge_names}")
    if next_knot and next_start is not None:
        lines.extend([
            "",
            f"🎯 Nút thắt đã chọn cho chu kỳ tiếp theo: {content.knot_name(next_knot)}",
            f"🚀 Chu kỳ mới bắt đầu từ {ddmmyyyy(next_start)}. Streak của bạn được giữ nguyên.",
        ])
    elif with_choice:
        lines.extend(["", "Bạn muốn tiếp tục với nút thắt nào cho chu kỳ tiếp theo? Bấm một nút bên dưới."])
    return "\n".join(lines)


def dashboard_values(now_dt, stats: dict, class_rows: list[list], top_rows: list[list]) -> list[list]:
    rows: list[list] = [
        ["Tự Học Lab — Dashboard"],
        [f"Cập nhật: {fmt_vn_datetime(now_dt)} (GMT+7)"],
        [],
        ["Chỉ số", "Giá trị"],
        ["Tổng lớp active", str(stats.get("classes", 0))],
        ["Tổng học viên active", str(stats.get("students", 0))],
        ["Học viên hoạt động hôm nay", str(stats.get("active_today", 0))],
        ["Nghỉ có xác nhận hôm nay", str(stats.get("rest_today", 0))],
        ["Chưa phản hồi hôm nay", str(stats.get("unconfirmed_today", 0))],
        ["Tỷ lệ hoàn thành hôm nay", f"{stats.get('rate_today', 0.0)}%"],
        [],
        ["Lớp", "Học viên", "Hoạt động", "Nghỉ", "Chưa phản hồi", "Tỷ lệ"],
    ]
    rows.extend(class_rows)
    rows.extend([[], ["🏆 Thành tích & Streak"]])
    rows.append(["Học viên", "Lớp", "Điểm", "Streak hiện tại", "Streak cao nhất", "Danh hiệu"])
    rows.extend(top_rows)
    return rows


def class_leaderboard(students: list[dict], points: dict[int, int], streaks: dict[int, dict],
                      badges: dict[int, list[dict]]) -> list[dict]:
    scores = {int(s["user_id"]): int(points.get(int(s["user_id"]), 0)) for s in students}
    ranks = competition_ranks(scores)
    result = []
    for s in students:
        uid = int(s["user_id"])
        st = streaks.get(uid) or {}
        b = badges.get(uid) or []
        result.append({
            "user_id": uid,
            "name": s.get("display_name") or "",
            "points": scores[uid],
            "rank": ranks[uid],
            "current_streak": int(st.get("current_streak") or 0),
            "longest_streak": int(st.get("longest_streak") or 0),
            "badges": [str(x.get("badge_name") or "") for x in b if x.get("badge_name")],
        })
    result.sort(key=lambda r: (r["rank"], r["name"].lower()))
    return result
