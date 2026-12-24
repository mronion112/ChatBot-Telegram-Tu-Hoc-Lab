"""Seed du lieu: wordbank DB + mock classes/students 3 lop x 10 nguoi + lich su 7 ngay."""
from datetime import datetime, time, timedelta

from . import content, lm2db, lm2report, lm2scoring
from .core import VN_TZ, log_event, utc_iso, vn_today
from .db import sb_insert, sb_select, sb_upsert

MOCK_TEACHERS = [
    (9900000101, "Cô Mai (mock)"),
    (9900000102, "Thầy Nam (mock)"),
]
CLASS_NAMES = ["Class 2026-1", "Class 2026-2", "Class 2026-3"]
MOCK_STUDENT_IDS = [9900000201 + i for i in range(30)]
STUDENT_NAMES = [
    "An Nguyễn", "Bảo Trần", "Chi Lê", "Dũng Phạm", "Em Hoàng",
    "Giang Vũ", "Hà Đặng", "Huy Bùi", "Ivy Đỗ", "Khoa Ngô",
    "Linh Dương", "Minh Lý", "Nam Trịnh", "Oanh Tạc", "Phúc Đinh",
    "Quân Thái", "Rosa Lâm", "Sơn Hà", "Trang Kiều", "Uyên Mạc",
    "Vinh Tôn", "Vy Cát", "Xuân Lưu", "Yến Quách", "Zane Võ",
    "Anh Phan", "Bình Chu", "Cường Tạ", "Duyên Hồ", "Hải Đoàn",
]
TRANSFER_UID = MOCK_STUDENT_IDS[9]
TRANSFER_DAYS_CLASS1 = 3


def _mock_username(i: int) -> str:
    return f"mock_sv_{i + 1:02d}"


def _mock_knot(i: int) -> str:
    keys = content.knot_keys()
    return keys[i % len(keys)]


def _mock_level(i: int) -> str:
    return content.cefr_levels()[i % len(content.cefr_levels())]


def seed_vocab() -> dict:
    words = content.vocabulary_words()
    rows = []
    for w in words:
        rows.append({
            "word": w["word"],
            "cefr": w["cefr"],
            "pos": w.get("pos") or "",
            "meaning_vi": w.get("meaning_vi") or "",
            "ipa": w.get("ipa") or "",
            "example_en": w.get("example_en") or "",
            "example_vi": w.get("example_vi") or "",
            "topic": w.get("topic") or "general",
            "source": "vocabulary_seed_v1",
        })
    inserted = 0
    for i in range(0, len(rows), 200):
        res = sb_upsert("lm2_vocab_words", rows[i:i + 200], "word,cefr", ignore=True)
        inserted += len(res)
    return {"total": len(rows), "inserted": inserted}


def _existing_mock_users() -> list[dict]:
    return sb_select("lm2_students", {"is_mock": "eq.true", "limit": "1"})


def _create_or_get_class(teacher_id: int, name: str) -> dict:
    name_key = name.lower()
    res = lm2db.rpc("lm2_rpc_create_class", {
        "p_teacher_id": teacher_id, "p_name": name, "p_name_key": name_key, "p_sheet_name": name,
    })
    if res.get("ok"):
        return lm2db.get_class(int(res["class_id"])) or {}
    cls = sb_select("lm2_classes", {"name_key": f"eq.{name_key}", "limit": "1"})
    if not cls:
        raise RuntimeError(f"seed class failed: {name} {res}")
    cls = cls[0]
    sb_insert(
        "lm2_teacher_classes",
        {"teacher_id": teacher_id, "class_id": int(cls["id"])},
        ignore=True, on_conflict="teacher_id,class_id",
    )
    return cls


def _pattern(global_idx: int, day: int) -> str:
    if global_idx == 0:
        return "COMPLETED"
    if global_idx == 1:
        return "REST_DAY" if day in (2, 4) else ("UNCONFIRMED" if day == 7 else "COMPLETED")
    if global_idx == 2:
        return "COMPLETED" if day <= 3 else "UNCONFIRMED"
    if global_idx == 3:
        return "COMPLETED"
    if global_idx == 4:
        return "REST_DAY" if day % 2 == 0 else "COMPLETED"
    rem = (global_idx * 3 + day) % 10
    if rem == 0:
        return "REST_DAY"
    if rem in (1, 2, 3):
        return "UNCONFIRMED"
    return "COMPLETED"


def seed_mock() -> dict:
    if _existing_mock_users():
        return {"already": True}
    today = vn_today()
    start = today - timedelta(days=6)

    for tid, name in MOCK_TEACHERS:
        sb_upsert(
            "lm2_teachers",
            {"user_id": tid, "display_name": name, "active": True, "is_mock": True},
            "user_id",
        )
    t1, t2 = MOCK_TEACHERS[0][0], MOCK_TEACHERS[1][0]
    class_rows = []
    for idx, name in enumerate(CLASS_NAMES):
        cls = _create_or_get_class(t1 if idx < 2 else t2, name)
        class_rows.append(cls)
        lm2db.enqueue_outbox(
            lm2scoring.class_sheet_record_key(int(cls["id"])), "class_sheet", {"class_id": int(cls["id"])}
        )
    class_ids = [int(c["id"]) for c in class_rows]

    student_rows = []
    for i, uid in enumerate(MOCK_STUDENT_IDS):
        student_rows.append({
            "user_id": uid,
            "username": _mock_username(i),
            "display_name": STUDENT_NAMES[i],
            "lang": "vi",
            "cefr_level": _mock_level(i),
            "knot": _mock_knot(i),
            "reminder_time": "10:00",
            "next_knot": None,
            "onboarding_done": True,
            "active": True,
            "is_mock": True,
        })
    sb_upsert("lm2_students", student_rows, "user_id")

    # membership ban dau: 10 nguoi/lop
    membership_rows = []
    current_class_for_uid = {}
    for i, uid in enumerate(MOCK_STUDENT_IDS):
        class_id = class_ids[i // 10]
        current_class_for_uid[uid] = class_id
        membership_rows.append({
            "class_id": class_id,
            "user_id": uid,
            "active": True,
            "joined_at": utc_iso(),
        })
    sb_insert("lm2_class_memberships", membership_rows)

    # mot hoc vien chuyen lop o ngay 4 de demo lich su
    transfer_res = lm2db.rpc("lm2_rpc_transfer_student", {
        "p_actor": t1, "p_user_id": TRANSFER_UID, "p_to_class": class_ids[1], "p_reason": "mock demo transfer",
    })
    current_class_for_uid[TRANSFER_UID] = class_ids[1]

    def class_for_day(uid: int, day: int) -> int:
        if uid == TRANSFER_UID and day <= TRANSFER_DAYS_CLASS1:
            return class_ids[0]
        return current_class_for_uid[uid]

    # cycles
    cycle_ids: dict[int, int] = {}
    for i, uid in enumerate(MOCK_STUDENT_IDS):
        res = lm2db.rpc("lm2_rpc_start_cycle", {
            "p_user_id": uid, "p_knot": _mock_knot(i), "p_start_date": start.isoformat(),
        })
        if not res.get("ok"):
            raise RuntimeError(f"seed cycle failed {uid}: {res}")
        cycle_ids[uid] = int(res["cycle_id"])

    # assignments
    assignment_rows = []
    for i, uid in enumerate(MOCK_STUDENT_IDS):
        knot = _mock_knot(i)
        for day in range(1, 8):
            d = start + timedelta(days=day - 1)
            snapshot = content.task_snapshot(day, knot)
            assignment_rows.append({
                "cycle_id": cycle_ids[uid],
                "user_id": uid,
                "class_id": class_for_day(uid, day),
                "local_date": d.isoformat(),
                "day_no": day,
                "knot": knot,
                "tasks_snapshot": snapshot,
                "content_version": content.content_version(),
                "sent_at": datetime.combine(d, time(10, 0), tzinfo=VN_TZ).isoformat(),
            })
    assignment_inserted = []
    for i in range(0, len(assignment_rows), 100):
        assignment_inserted.extend(sb_insert("lm2_daily_assignments", assignment_rows[i:i + 100]))
    assignment_id_by_key = {
        (int(a["user_id"]), str(a["local_date"])[:10]): int(a["id"])
        for a in assignment_inserted
    }

    status_rows = []
    completion_rows = []
    ledger_rows = []
    streak_rows = []
    badge_rows = []
    outbox_rows = []
    note_rows = []
    vocab_rows = []
    milestones = content.badge_milestones()
    notes_spec = {0: 7, 3: 6, 5: 3, 10: 7, 13: 5, 20: 7, 24: 4}
    note_texts = {
        0: "Hôm nay mình nói trôi chảy hơn một chút.",
        3: "Mình thấy dễ hơn khi bắt đầu bằng ý chính.",
        5: "Khó nhất là dùng cụm mới trong câu hỏi.",
        10: "Đọc một đoạn ngắn lúc nghỉ giải lao khá hợp.",
        13: "Áp dụng điểm sửa vào câu mới đã rõ hơn.",
        20: "Nghe 3 phút sau khi pha cà phê khá hợp.",
        24: "Tự thu âm 45 giây và thấy đỡ ngập ngừng hơn.",
    }
    vocab_spec = {0: 3, 3: 3, 10: 2, 20: 3}

    for i, uid in enumerate(MOCK_STUDENT_IDS):
        cur = 0
        longest = 0
        last_active = None
        knot = _mock_knot(i)
        for day in range(1, 8):
            d = start + timedelta(days=day - 1)
            d_iso = d.isoformat()
            cid = class_for_day(uid, day)
            aid = assignment_id_by_key.get((uid, d_iso))
            snapshot = content.task_snapshot(day, knot)
            task_ids = snapshot["task_ids"]
            status = _pattern(i, day)
            completed_ids: list[str] = []
            completed_at = None
            points_awarded = 0
            if status == "COMPLETED":
                count = 1 + ((i + day) % 3)
                completed_ids = task_ids[:count]
                completed_at = datetime.combine(d, time(10, 30), tzinfo=VN_TZ).isoformat()
                points_awarded = 5
                for tid, task in zip(task_ids, snapshot["tasks"]):
                    if tid in completed_ids:
                        completion_rows.append({
                            "assignment_id": aid,
                            "user_id": uid,
                            "local_date": d_iso,
                            "task_id": tid,
                            "title_snapshot": task["title"],
                            "completed_at": completed_at,
                        })
                ledger_rows.append({
                    "user_id": uid,
                    "local_date": d_iso,
                    "points": 5,
                    "reason": "DAILY_TASK",
                    "idempotency_key": f"DAILY_TASK:{uid}:{d_iso}",
                })
                cur, longest = lm2scoring.compute_streak(cur, longest, last_active, d)
                last_active = d
            status_rows.append({
                "user_id": uid,
                "local_date": d_iso,
                "assignment_id": aid,
                "class_id": cid,
                "cycle_id": cycle_ids[uid],
                "day_no": day,
                "status": status,
                "completed_count": len(completed_ids),
                "confirmed_at": completed_at,
                "points_awarded": points_awarded,
            })
            outbox_rows.append({
                "record_key": lm2scoring.sheet_record_key(cid, uid, d_iso),
                "kind": "daily_record",
                "payload": {"class_id": cid, "user_id": uid, "local_date": d_iso},
                "status": "pending",
                "attempts": 0,
                "last_error": None,
                "next_attempt_at": utc_iso(),
                "updated_at": utc_iso(),
            })
        streak_rows.append({
            "user_id": uid,
            "current_streak": cur,
            "longest_streak": longest,
            "last_active_date": last_active.isoformat() if last_active else None,
            "updated_at": utc_iso(),
        })
        for m in milestones:
            if int(m["days"]) <= longest:
                badge_rows.append({
                    "user_id": uid,
                    "milestone_days": int(m["days"]),
                    "badge_name": m["name"],
                    "awarded_at": utc_iso(),
                })
        if i in notes_spec:
            day = notes_spec[i]
            d = start + timedelta(days=day - 1)
            note_rows.append({
                "user_id": uid,
                "local_date": d.isoformat(),
                "cycle_id": cycle_ids[uid],
                "day_no": day,
                "class_id": class_for_day(uid, day),
                "text": note_texts[i],
                "is_late": False,
            })
        if i in vocab_spec:
            level = _mock_level(i)
            picked = content.vocab_words_for_level(level)[:vocab_spec[i]]
            d7 = today.isoformat()
            for w in picked:
                vocab_rows.append({
                    "user_id": uid,
                    "word_id": None,
                    "word_text": w["word"],
                    "meaning_vi": w["meaning_vi"],
                    "ipa": w.get("ipa") or "",
                    "cefr": w["cefr"],
                    "local_date": d7,
                })

    for i in range(0, len(completion_rows), 100):
        sb_insert("lm2_task_completions", completion_rows[i:i + 100])
    for i in range(0, len(status_rows), 100):
        sb_upsert("lm2_daily_status", status_rows[i:i + 100], "user_id,local_date", ignore=True)
    for i in range(0, len(ledger_rows), 100):
        sb_insert("lm2_points_ledger", ledger_rows[i:i + 100], ignore=True, on_conflict="idempotency_key")
    sb_upsert("lm2_streak_state", streak_rows, "user_id")
    for i in range(0, len(badge_rows), 100):
        sb_insert("lm2_badges", badge_rows[i:i + 100], ignore=True, on_conflict="user_id,milestone_days")
    for i in range(0, len(outbox_rows), 100):
        sb_upsert("lm2_sheet_outbox", outbox_rows[i:i + 100], "record_key", ignore=False)
    if note_rows:
        sb_insert("lm2_notes", note_rows)
    if vocab_rows:
        sb_insert("lm2_student_vocab", vocab_rows, ignore=True, on_conflict="user_id,word_text")

    # Register Log: REGISTERED cho tung hoc vien
    event_rows = []
    for i, uid in enumerate(MOCK_STUDENT_IDS):
        class_id = class_ids[i // 10]
        event_rows.append({
            "user_id": uid,
            "event": "REGISTERED",
            "class_id": class_id,
            "old_class_id": None,
            "cefr_level": _mock_level(i),
            "knot": _mock_knot(i),
            "reminder_time": "10:00",
            "actor_id": uid,
            "meta": {"mock": True},
        })
    events_inserted = sb_insert("lm2_events", event_rows)
    register_outbox = []
    students_by_id = {int(r["user_id"]): r for r in student_rows}
    class_name_by_id = {int(c["id"]): c["name"] for c in class_rows}
    for i, event in enumerate(events_inserted):
        uid = int(event["user_id"])
        idx = MOCK_STUDENT_IDS.index(uid)
        class_id = class_ids[idx // 10]
        values = lm2report.register_log_row(
            event, students_by_id.get(uid), "", class_name_by_id.get(class_id, ""), "mock"
        )
        register_outbox.append({
            "record_key": lm2scoring.register_record_key(int(event["id"])),
            "kind": "register_log",
            "payload": {"values": values},
            "status": "pending",
            "attempts": 0,
            "last_error": None,
            "next_attempt_at": utc_iso(),
            "updated_at": utc_iso(),
        })
    if transfer_res.get("ok") and transfer_res.get("event_id"):
        event = lm2db.event_by_id(int(transfer_res["event_id"]))
        if event:
            values = lm2report.register_log_row(
                event, students_by_id.get(TRANSFER_UID),
                class_name_by_id.get(class_ids[0], ""), class_name_by_id.get(class_ids[1], ""),
                f"teacher:{t1}",
            )
            register_outbox.append({
                "record_key": lm2scoring.register_record_key(int(event["id"])),
                "kind": "register_log",
                "payload": {"values": values},
                "status": "pending",
                "attempts": 0,
                "last_error": None,
                "next_attempt_at": utc_iso(),
                "updated_at": utc_iso(),
            })
    for i in range(0, len(register_outbox), 100):
        sb_upsert("lm2_sheet_outbox", register_outbox[i:i + 100], "record_key", ignore=False)

    return {
        "classes": [c["name"] for c in class_rows],
        "students": len(MOCK_STUDENT_IDS),
        "assignments": len(assignment_rows),
        "outbox": len(outbox_rows) + len(register_outbox),
    }


def seed_all() -> dict:
    vocab = seed_vocab()
    mock = seed_mock()
    return {"vocab": vocab, "mock": mock}
