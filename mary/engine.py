from datetime import date, datetime, timedelta

from . import ai, db, tg
from .core import (
    ADMIN_IDS,
    DEFAULT_APP_MODE,
    VN_TZ,
    day_close_dt,
    log_event,
    parse_date,
    utc_iso,
    vn_dt,
    vn_today,
)
from .i18n import safe_lang, t
from .playbook import next_step, suggestion
from .report import (
    badge_name,
    badge_reason,
    build_badge_draft,
    build_final_summary,
    build_leaderboard_text,
    build_student_report,
    draft_keyboard,
)
from .scoring import (
    BADGE_ORDER,
    STREAK_MILESTONES,
    badge_keys_from_flags,
    classify_message,
    current_streak,
    flags_to_kinds,
    is_duplicate,
    max_streak,
    merge_ai_flags,
    needs_ai_hint,
    parse_practice_day,
    rank_rows,
)

BADGE_REASON_TOKEN = {
    "enthusiastic": "helping",
    "reflective": "reflection",
    "finder": "discovery",
    "diligent": "diligent",
    "overcome": "overcome",
    "comfort": "comfort",
}


# ---------- users & roles ----------

def display_name_of(tg_user: dict) -> str:
    if not tg_user:
        return "—"
    name = " ".join(x for x in [tg_user.get("first_name"), tg_user.get("last_name")] if x).strip()
    return name or tg_user.get("username") or str(tg_user.get("id", "—"))


def get_user(user_id: int) -> dict | None:
    return db.sb_select_one("mary_users", {"user_id": f"eq.{int(user_id)}"})


def upsert_user(tg_user: dict) -> dict:
    uid = int(tg_user["id"])
    row = {
        "user_id": uid,
        "username": tg_user.get("username") or "",
        "display_name": display_name_of(tg_user),
        "updated_at": utc_iso(),
    }
    rows = db.sb_upsert("mary_users", row, "user_id")
    if rows:
        return rows[0]
    return {**row, "onboarding_step": 0, "lang": "vi", "dm_started": False}


def update_user(user_id: int, patch: dict) -> None:
    db.sb_patch("mary_users", {"user_id": f"eq.{int(user_id)}"}, {**patch, "updated_at": utc_iso()})


def user_lang(user_or_id) -> str:
    if isinstance(user_or_id, dict):
        return safe_lang(user_or_id.get("lang"))
    user = get_user(int(user_or_id))
    return safe_lang(user.get("lang")) if user else "vi"


def get_role(user_id: int) -> str | None:
    uid = int(user_id)
    if uid in ADMIN_IDS:
        return "admin"
    try:
        row = db.sb_select_one("user_roles", {"user_id": f"eq.{uid}", "select": "role"})
    except Exception as exc:
        log_event("role_lookup_error", user_id=uid, error=str(exc))
        return None
    if not row:
        return None
    role = row.get("role")
    return role if role in ("admin", "manager") else "manager"


def is_teacher(user_id: int) -> bool:
    return get_role(user_id) in ("admin", "manager")


def admin_ids() -> set[int]:
    ids = set(ADMIN_IDS)
    try:
        rows = db.sb_select_all("user_roles", {"role": "eq.admin", "select": "user_id"})
        ids.update(int(r["user_id"]) for r in rows if r.get("user_id"))
    except Exception:
        pass
    return ids


def grant_manager(actor_id: int, target_id: int) -> tuple[bool, str]:
    if get_role(actor_id) != "admin":
        return False, "admin_only"
    if int(target_id) in ADMIN_IDS:
        return False, "cannot_override_admin"
    db.sb_upsert(
        "user_roles",
        {"user_id": int(target_id), "role": "manager", "granted_by": int(actor_id)},
        "user_id",
    )
    return True, "granted"


def revoke_role(actor_id: int, target_id: int) -> tuple[bool, str]:
    if get_role(actor_id) != "admin":
        return False, "admin_only"
    if int(target_id) in ADMIN_IDS or get_role(target_id) == "admin":
        return False, "cannot_remove_admin"
    db.sb_delete("user_roles", {"user_id": f"eq.{int(target_id)}"})
    return True, "revoked"


# ---------- flows ----------

def get_flow(user_id: int) -> dict | None:
    return db.sb_select_one("mary_flows", {"user_id": f"eq.{int(user_id)}"})


def set_flow(user_id: int, flow: str, payload: dict | None = None) -> None:
    db.sb_upsert(
        "mary_flows",
        {"user_id": int(user_id), "flow": flow, "payload": payload or {}, "updated_at": utc_iso()},
        "user_id",
    )


def clear_flow(user_id: int) -> None:
    try:
        db.sb_delete("mary_flows", {"user_id": f"eq.{int(user_id)}"})
    except Exception:
        pass


# ---------- campaigns ----------

def get_campaign(campaign_id: int) -> dict | None:
    return db.sb_select_one("mary_campaigns", {"id": f"eq.{int(campaign_id)}"})


def get_campaign_by_chat(chat_id: int) -> dict | None:
    return db.sb_select_one("mary_campaigns", {"group_chat_id": f"eq.{int(chat_id)}"})


def list_campaigns(limit: int = 50) -> list[dict]:
    return db.sb_select("mary_campaigns", {"select": "*", "order": "id.desc", "limit": str(limit)})


def ensure_legacy_group(chat_id: int, title: str) -> None:
    try:
        db.sb_upsert("groups", {"chat_id": int(chat_id), "title": title or str(chat_id)}, "chat_id")
    except Exception as exc:
        log_event("legacy_group_error", chat_id=chat_id, error=str(exc))


def ensure_campaign(chat_id: int, title: str, created_by: int | None = None) -> dict:
    row = get_campaign_by_chat(chat_id)
    if row:
        if title and row.get("group_title") != title:
            db.sb_patch("mary_campaigns", {"id": f"eq.{row['id']}"}, {"group_title": title})
            row["group_title"] = title
        return row
    data = {
        "group_chat_id": int(chat_id),
        "group_title": title or str(chat_id),
        "start_date": vn_today().isoformat(),
        "status": DEFAULT_APP_MODE,
        "closed": False,
    }
    if created_by:
        data["created_by"] = int(created_by)
    inserted = db.sb_insert("mary_campaigns", data, ignore=True, on_conflict="group_chat_id")
    ensure_legacy_group(chat_id, title or str(chat_id))
    if inserted:
        return inserted[0]
    return get_campaign_by_chat(chat_id) or {**data, "id": 0}


def campaign_day(campaign: dict, on_date: date | None = None) -> int:
    start = parse_date(campaign.get("start_date"))
    if not start:
        return 0
    return ((on_date or vn_today()) - start).days + 1


def campaign_end_date(campaign: dict) -> date | None:
    start = parse_date(campaign.get("start_date"))
    return start + timedelta(days=6) if start else None


def select_campaign(teacher_id: int, campaign: dict) -> None:
    ensure_legacy_group(campaign["group_chat_id"], campaign.get("group_title") or str(campaign["group_chat_id"]))
    db.sb_upsert(
        "teacher_sessions",
        {
            "teacher_id": int(teacher_id),
            "current_chat_id": int(campaign["group_chat_id"]),
            "updated_at": utc_iso(),
        },
        "teacher_id",
    )


def get_selected_campaign(teacher_id: int) -> dict | None:
    sess = db.sb_select_one("teacher_sessions", {"teacher_id": f"eq.{int(teacher_id)}"})
    if not sess or not sess.get("current_chat_id"):
        return None
    return get_campaign_by_chat(int(sess["current_chat_id"]))


def get_session_campaign(teacher_id: int) -> tuple[int | None, dict | None, dict | None]:
    cid = int(teacher_id)
    sess = db.sb_select_one("teacher_sessions", {"teacher_id": f"eq.{cid}"})
    if not sess or not sess.get("current_chat_id"):
        return None, None, sess
    campaign = get_campaign_by_chat(int(sess["current_chat_id"]))
    return sess.get("current_chat_id"), campaign, sess


def update_campaign(campaign_id: int, patch: dict) -> None:
    db.sb_patch("mary_campaigns", {"id": f"eq.{int(campaign_id)}"}, patch)


def has_closed_days(campaign_id: int) -> bool:
    row = db.sb_select_one("mary_closed_days", {"campaign_id": f"eq.{int(campaign_id)}", "select": "day_date"})
    return bool(row)


def is_day_closed(campaign_id: int, day_date: date) -> bool:
    row = db.sb_select_one(
        "mary_closed_days",
        {"campaign_id": f"eq.{int(campaign_id)}", "day_date": f"eq.{day_date.isoformat()}", "select": "day_date"},
    )
    return bool(row)


def ensure_member(campaign_id: int, user_id: int) -> None:
    db.sb_upsert(
        "mary_members",
        {"campaign_id": int(campaign_id), "user_id": int(user_id)},
        "campaign_id,user_id",
        ignore=True,
    )


def get_member_users(campaign_id: int) -> list[dict]:
    member_rows = db.sb_select_all("mary_members", {"campaign_id": f"eq.{int(campaign_id)}", "select": "user_id"})
    ids = [int(r["user_id"]) for r in member_rows if r.get("user_id")]
    if not ids:
        return []
    users = db.sb_select_all("mary_users", {"user_id": f"in.({','.join(map(str, ids))})"})
    by_id = {int(u["user_id"]): u for u in users}
    result = []
    for uid in ids:
        user = by_id.get(uid)
        if not user:
            continue
        if int(user.get("onboarding_step") or 0) < 5:
            continue
        if uid in ADMIN_IDS:
            continue
        result.append(user)
    return result


def resolve_group_url(campaign: dict) -> str | None:
    if campaign.get("group_link"):
        return campaign["group_link"]
    chat_id = int(campaign["group_chat_id"])
    url = None
    try:
        chat = tg.get_chat(chat_id)
        if chat:
            if chat.get("username"):
                url = f"https://t.me/{chat['username']}"
            elif chat.get("invite_link"):
                url = chat["invite_link"]
        if url:
            update_campaign(campaign["id"], {"group_link": url})
            campaign["group_link"] = url
            return url
    except Exception:
        pass
    digits = str(abs(chat_id))
    if digits.startswith("100"):
        digits = digits[3:]
    return f"https://t.me/c/{digits}" if chat_id < 0 else None


# ---------- messages & scoring ----------

def insert_group_message(campaign: dict, chat_id: int, message: dict) -> dict | None:
    uid = int(message["from"]["id"])
    sent_at = (
        datetime.fromtimestamp(int(message["date"]), tz=VN_TZ)
        if message.get("date")
        else vn_dt()
    )
    reply = message.get("reply_to_message") or {}
    reply_from = reply.get("from") or {}
    reply_uid = reply_from.get("id")
    if reply_uid is not None:
        reply_uid = int(reply_uid)
        if reply_uid == uid:
            reply_uid = None
    row = {
        "campaign_id": int(campaign["id"]),
        "chat_id": int(chat_id),
        "message_id": int(message["message_id"]),
        "user_id": uid,
        "reply_to_user_id": reply_uid,
        "text": (message.get("text") or "")[:4000],
        "sent_at": utc_iso(sent_at),
        "day_date": sent_at.date().isoformat(),
    }
    inserted = db.sb_upsert("mary_messages", row, "chat_id,message_id", ignore=True)
    return inserted[0] if inserted else None


def _patch_message(message_row_id: int, patch: dict) -> None:
    db.sb_patch("mary_messages", {"id": f"eq.{message_row_id}"}, patch)


def score_message(row: dict, campaign: dict, user: dict | None) -> dict:
    if row.get("processed"):
        return {"skipped": "processed"}
    cid = int(campaign["id"])
    uid = int(row["user_id"])
    text = row.get("text") or ""
    msg_dt = vn_dt(row.get("sent_at"))
    msg_date = msg_dt.date()
    start = parse_date(campaign.get("start_date"))
    end = campaign_end_date(campaign) if start else None

    def ignore(reason: str) -> dict:
        _patch_message(
            row["id"],
            {"processed": True, "processed_at": utc_iso(), "status": "none", "kinds": [], "flags": {"ignored": reason}},
        )
        return {"skipped": reason}

    if campaign.get("status") != "live" or campaign.get("closed"):
        return ignore("not_live")
    if not start or not end or msg_date < start or msg_date > end:
        return ignore("outside_campaign")
    if is_day_closed(cid, end):
        return ignore("ended")
    if not user or int(user.get("onboarding_step") or 0) < 5 or is_teacher(uid):
        return ignore("not_onboarded")

    ensure_member(cid, uid)

    prior_rows = db.sb_select(
        "mary_messages",
        {
            "campaign_id": f"eq.{cid}",
            "user_id": f"eq.{uid}",
            "id": f"neq.{row['id']}",
            "select": "text",
            "order": "id.desc",
            "limit": "100",
        },
    )
    if is_duplicate(text, [r.get("text") for r in prior_rows]):
        _patch_message(
            row["id"],
            {
                "processed": True,
                "processed_at": utc_iso(),
                "status": "none",
                "kinds": [],
                "flags": {"duplicate": True},
                "score": 0,
                "evidence": text.strip()[:160],
            },
        )
        return {"duplicate": True}

    flags = classify_message(text, bool(row.get("reply_to_user_id")))
    if flags.get("noise"):
        _patch_message(
            row["id"],
            {"processed": True, "processed_at": utc_iso(), "status": "none", "kinds": [], "flags": {"noise": True}},
        )
        return {"noise": True}

    cfg = ai.resolve_ai(uid)
    if cfg.get("enabled"):
        if needs_ai_hint(flags, text) or (
            flags.get("mentioned") and not flags.get("practice") and len(text) >= 40
        ):
            ai_flags = ai.ai_classify(cfg, text)
            if ai_flags:
                flags = merge_ai_flags(flags, ai_flags)
                flags["ai_used"] = True

    practice_day, _ = parse_practice_day(text, msg_date, start)
    if not (start <= practice_day <= end):
        practice_day = msg_date

    existing_practice = db.sb_select_one(
        "mary_points",
        {
            "campaign_id": f"eq.{cid}",
            "user_id": f"eq.{uid}",
            "day_date": f"eq.{practice_day.isoformat()}",
            "kind": "in.(practice_on_time,practice_late)",
            "select": "id,kind",
        },
    )

    points_to_add: list[dict] = []
    kinds: list[str] = []
    status = "none"
    evidence = text.strip()[:160]

    if flags.get("practice"):
        if existing_practice:
            flags["second_practice"] = True
            status = "reported"
        else:
            late = (
                practice_day < msg_date
                or msg_dt > day_close_dt(practice_day)
                or is_day_closed(cid, practice_day)
            )
            kind = "practice_late" if late else "practice_on_time"
            pts = 4 if late else 5
            points_to_add.append(
                {
                    "campaign_id": cid,
                    "user_id": uid,
                    "day_date": practice_day.isoformat(),
                    "message_id": row["id"],
                    "kind": kind,
                    "points": pts,
                    "reason": kind,
                    "late": late,
                }
            )
            kinds.append(kind)
            flags["practice_awarded"] = True
            flags["late"] = late
            flags["practice_day"] = practice_day.isoformat()
            plan = db.sb_select_one(
                "mary_plans",
                {
                    "campaign_id": f"eq.{cid}",
                    "user_id": f"eq.{uid}",
                    "plan_date": f"eq.{practice_day.isoformat()}",
                    "select": "mode",
                },
            )
            flags["plan_missing"] = plan is None
            flags["plan_mode"] = plan.get("mode") if plan else None
            status = "reported"
    elif flags.get("mentioned"):
        status = "mentioned"

    point_map = {"discovery": 3, "reflection": 2, "helping": 2}
    for kind in flags_to_kinds(flags):
        points_to_add.append(
            {
                "campaign_id": cid,
                "user_id": uid,
                "day_date": msg_date.isoformat(),
                "message_id": row["id"],
                "kind": kind,
                "points": point_map[kind],
                "reason": kind,
                "late": False,
            }
        )
        kinds.append(kind)

    if points_to_add:
        try:
            db.sb_insert("mary_points", points_to_add, ignore=True)
        except Exception as exc:
            log_event("points_insert_error", error=str(exc), message_id=row["id"])
            for p in points_to_add:
                try:
                    db.sb_insert(
                        "mary_points",
                        p,
                        ignore=True,
                        on_conflict="campaign_id,user_id,day_date,message_id,kind",
                    )
                except Exception as exc2:
                    log_event("point_insert_skip", error=str(exc2), kind=p.get("kind"))

    total_score = sum(p["points"] for p in points_to_add)
    practice_day_col = practice_day.isoformat() if flags.get("practice") else None
    _patch_message(
        row["id"],
        {
            "processed": True,
            "processed_at": utc_iso(),
            "practice_day": practice_day_col,
            "score": total_score,
            "kinds": kinds,
            "flags": flags,
            "status": status,
            "evidence": evidence,
        },
    )

    if flags.get("practice_awarded") and flags.get("late") and user.get("dm_started"):
        lang = safe_lang(user.get("lang"))
        day_n = (practice_day - start).days + 1
        tg.send_msg(uid, t(lang, "daily.late_confirm", day=day_n))

    return {"status": status, "score": total_score, "kinds": kinds, "late": bool(flags.get("late"))}


def score_stored_message(row: dict, campaign: dict, user: dict | None) -> dict:
    return score_message(row, campaign, user)


# ---------- points / badges / leaderboard ----------

def campaign_points(campaign_id: int) -> list[dict]:
    return db.sb_select_all(
        "mary_points",
        {
            "campaign_id": f"eq.{int(campaign_id)}",
            "select": "id,user_id,day_date,kind,points,message_id,late,created_at",
        },
    )


def get_badges(campaign_id: int, day_date: date | None = None) -> list[dict]:
    params = {"campaign_id": f"eq.{int(campaign_id)}", "select": "*"}
    if day_date:
        params["day_date"] = f"eq.{day_date.isoformat()}"
    rows = db.sb_select_all("mary_badges", params)
    if not rows:
        return []
    ids = sorted({int(r["user_id"]) for r in rows if r.get("user_id")})
    users = db.sb_select_all("mary_users", {"user_id": f"in.({','.join(map(str, ids))})", "select": "user_id,display_name"})
    name_map = {int(u["user_id"]): u.get("display_name") or "—" for u in users}
    for r in rows:
        r["display_name"] = name_map.get(int(r["user_id"]), "—")
    return rows


def _snapshot_rows(campaign_id: int, day_date: date) -> list[dict]:
    return db.sb_select_all(
        "mary_daily_snapshots",
        {
            "campaign_id": f"eq.{int(campaign_id)}",
            "day_date": f"eq.{day_date.isoformat()}",
            "select": "*",
        },
    )


def leaderboard_rows(campaign: dict, day_date: date | None = None) -> list[dict]:
    cid = int(campaign["id"])
    target = day_date or vn_today()
    snap = _snapshot_rows(cid, target)
    if snap:
        users = db.sb_select_all(
            "mary_users",
            {
                "user_id": f"in.({','.join(str(int(r['user_id'])) for r in snap)})",
                "select": "user_id,display_name",
            },
        )
        names = {int(u["user_id"]): u.get("display_name") or "—" for u in users}
        rows = [
            {
                "user_id": int(r["user_id"]),
                "display_name": names.get(int(r["user_id"]), "—"),
                "rank": r.get("rank", 0),
                "total": r.get("total", 0),
                "practice": r.get("practice", 0),
                "contribution": r.get("contribution", 0),
                "streak": r.get("streak", 0),
            }
            for r in snap
        ]
        rows.sort(key=lambda r: (r["rank"], r["display_name"]))
        return rows

    members = get_member_users(cid)
    if not members:
        return []
    points = campaign_points(cid)
    start = parse_date(campaign.get("start_date"))
    end = campaign_end_date(campaign) or target
    limit_day = min(target, end)
    by_user: dict[int, list[dict]] = {}
    for p in points:
        by_user.setdefault(int(p["user_id"]), []).append(p)
    totals = []
    for u in members:
        uid = int(u["user_id"])
        ups = by_user.get(uid, [])
        dates = {date.fromisoformat(p["day_date"]) for p in ups if p.get("kind", "").startswith("practice")}
        totals.append(
            {
                "user_id": uid,
                "display_name": u.get("display_name") or "—",
                "total": sum(int(p.get("points", 0)) for p in ups),
                "practice": sum(int(p.get("points", 0)) for p in ups if p.get("kind", "").startswith("practice")),
                "contribution": sum(int(p.get("points", 0)) for p in ups if not p.get("kind", "").startswith("practice")),
                "streak": max_streak(dates, start, limit_day),
            }
        )
    return rank_rows(totals)


def get_draft(campaign: dict, day_date: date, kind: str) -> str:
    row = db.sb_select_one(
        "mary_admin_drafts",
        {
            "campaign_id": f"eq.{int(campaign['id'])}",
            "day_date": f"eq.{day_date.isoformat()}",
            "kind": f"eq.{kind}",
            "select": "text",
        },
    )
    if row and row.get("text"):
        return row["text"]
    day_num = ((day_date - parse_date(campaign.get("start_date"))).days + 1) if parse_date(campaign.get("start_date")) else 1
    if kind == "badges":
        return build_badge_draft(day_num, day_date, get_badges(campaign["id"], day_date), lang="vi")
    leaders = leaderboard_rows(campaign, day_date)
    streaks = [{"display_name": r["display_name"], "streak": r.get("streak", 0)} for r in leaders]
    return build_final_summary(campaign.get("group_title") or "", leaders, streaks, get_badges(campaign["id"]), lang="vi")


def maybe_send_admin_draft(campaign: dict, day_date: date, kind: str, text: str) -> bool:
    inserted = db.sb_insert(
        "mary_admin_drafts",
        {
            "campaign_id": int(campaign["id"]),
            "day_date": day_date.isoformat(),
            "kind": kind,
            "text": text,
        },
        ignore=True,
        on_conflict="campaign_id,day_date,kind",
    )
    if not inserted:
        return False
    for aid in sorted(admin_ids()):
        lang = user_lang(aid)
        kb = draft_keyboard(lang, int(campaign["id"]), kind, day_date, day_date.isoformat())
        tg.send_msg(aid, text, kb)
    return True


def student_summary(campaign: dict, user_id: int) -> dict:
    cid = int(campaign["id"])
    points = [p for p in campaign_points(cid) if int(p["user_id"]) == int(user_id)]
    start = parse_date(campaign.get("start_date"))
    end = campaign_end_date(campaign) or vn_today()
    dates = {date.fromisoformat(p["day_date"]) for p in points if p.get("kind", "").startswith("practice")}
    total = sum(int(p.get("points", 0)) for p in points)
    practice = sum(int(p.get("points", 0)) for p in points if p.get("kind", "").startswith("practice"))
    contribution = total - practice
    board = leaderboard_rows(campaign)
    rank = next((r["rank"] for r in board if int(r["user_id"]) == int(user_id)), None)
    badges = [b for b in get_badges(cid) if int(b["user_id"]) == int(user_id)]
    return {
        "total": total,
        "practice": practice,
        "contribution": contribution,
        "rank": rank,
        "max_streak": max_streak(dates, start, min(vn_today(), end)),
        "current_streak": current_streak(dates, min(vn_today(), end)),
        "badges": badges,
    }


def student_latest_campaign(user_id: int) -> dict | None:
    try:
        rows = db.sb_select_all(
            "mary_members",
            {"user_id": f"eq.{int(user_id)}", "select": "campaign_id,joined_at", "order": "joined_at.desc"},
        )
    except Exception:
        return None
    for row in rows:
        campaign = get_campaign(int(row["campaign_id"]))
        if campaign:
            return campaign
    return None


# ---------- closing a day ----------

def _close_day_impl(campaign: dict, day_date: date) -> dict:
    cid = int(campaign["id"])
    start = parse_date(campaign.get("start_date"))
    end = campaign_end_date(campaign) or day_date
    day_num = ((day_date - start).days + 1) if start else 1
    now_iso = utc_iso()

    if campaign.get("status") == "live":
        unprocessed = db.sb_select_all(
            "mary_messages",
            {
                "campaign_id": f"eq.{cid}",
                "day_date": f"eq.{day_date.isoformat()}",
                "processed": "eq.false",
                "select": "*",
            },
        )
        for row in unprocessed:
            try:
                score_stored_message(row, campaign, get_user(int(row["user_id"])))
            except Exception as exc:
                log_event("close_process_message_error", message_id=row.get("id"), error=str(exc))

    members = get_member_users(cid)
    points = campaign_points(cid)
    messages_day = db.sb_select_all(
        "mary_messages",
        {
            "campaign_id": f"eq.{cid}",
            "day_date": f"eq.{day_date.isoformat()}",
            "select": "id,user_id,text,status,flags,score,kinds,practice_day,sent_at,processed",
        },
    )
    messages_day = [m for m in messages_day if m.get("processed")]
    plans_rows = db.sb_select_all(
        "mary_plans",
        {"campaign_id": f"eq.{cid}", "plan_date": f"eq.{day_date.isoformat()}", "select": "user_id,mode"},
    )
    plans_map = {int(r["user_id"]): r.get("mode") for r in plans_rows}
    existing_badges = get_badges(cid)
    existing_badge_keys = {(int(b["user_id"]), b.get("badge_key")) for b in existing_badges}

    points_by_user: dict[int, list[dict]] = {}
    for p in points:
        points_by_user.setdefault(int(p["user_id"]), []).append(p)
    messages_by_user: dict[int, list[dict]] = {}
    for m in messages_day:
        messages_by_user.setdefault(int(m["user_id"]), []).append(m)

    summary_rows = []
    status_rows = []
    new_badges = []

    for user in members:
        uid = int(user["user_id"])
        ups = points_by_user.get(uid, [])
        day_key = day_date.isoformat()
        day_pts = [p for p in ups if str(p.get("day_date"))[:10] == day_key]
        practice_day_pts = sum(int(p.get("points", 0)) for p in day_pts if p.get("kind", "").startswith("practice"))
        contribution_day_pts = sum(int(p.get("points", 0)) for p in day_pts if not p.get("kind", "").startswith("practice"))
        total = sum(int(p.get("points", 0)) for p in ups)
        practice_total = sum(int(p.get("points", 0)) for p in ups if p.get("kind", "").startswith("practice"))
        contribution_total = total - practice_total
        dates = {date.fromisoformat(str(p["day_date"])[:10]) for p in ups if p.get("kind", "").startswith("practice")}
        max_str = max_streak(dates, start, min(day_date, end))
        cur_str = current_streak(dates, day_date)

        user_msgs = messages_by_user.get(uid, [])
        practice_msgs = [
            m for m in user_msgs
            if (m.get("flags") or {}).get("practice") and str(m.get("practice_day") or "")[:10] == day_key
        ]
        mentioned_msgs = [
            m for m in user_msgs
            if (m.get("flags") or {}).get("mentioned") and not m.get("practice_day")
        ]
        if practice_day_pts > 0 or practice_msgs:
            status = "reported"
        elif mentioned_msgs:
            status = "mentioned"
        else:
            status = "none"
        evidence = ""
        if practice_msgs:
            evidence = (practice_msgs[0].get("text") or "").strip()[:160]
        elif mentioned_msgs:
            evidence = (mentioned_msgs[0].get("text") or "").strip()[:160]

        status_rows.append(
            {
                "campaign_id": cid,
                "user_id": uid,
                "day_date": day_key,
                "status": status,
                "practice_points": practice_day_pts,
                "contribution_points": contribution_day_pts,
                "evidence": evidence or None,
                "plan_mode": plans_map.get(uid),
                "closed": True,
                "closed_at": now_iso,
            }
        )
        summary_rows.append(
            {
                "user_id": uid,
                "display_name": user.get("display_name") or "—",
                "total": total,
                "practice": practice_total,
                "contribution": contribution_total,
                "streak": max_str,
                "current_streak": cur_str,
                "status": status,
                "evidence": evidence,
                "plan_missing": status == "reported" and not plans_map.get(uid),
                "day_points": day_pts,
                "user": user,
                "_badge_candidates": {},
            }
        )

        candidates: dict[str, str] = {}
        for m in user_msgs:
            fl = m.get("flags") or {}
            if fl.get("helping"):
                candidates.setdefault("enthusiastic", "helping")
            if fl.get("reflection"):
                candidates.setdefault("reflective", "reflection")
            if fl.get("discovery"):
                candidates.setdefault("finder", "discovery")
            if fl.get("effort") or fl.get("second_practice"):
                candidates.setdefault("diligent", "diligent")
            if fl.get("overcoming"):
                candidates.setdefault("overcome", "overcome")
            if fl.get("comfort_zone"):
                candidates.setdefault("comfort", "comfort")
        for milestone, key in STREAK_MILESTONES.items():
            if max_str >= milestone:
                candidates.setdefault(key, key)
        summary_rows[-1]["_badge_candidates"] = candidates
        for key, reason in candidates.items():
            if (uid, key) in existing_badge_keys:
                continue
            new_badges.append(
                {
                    "campaign_id": cid,
                    "user_id": uid,
                    "badge_key": key,
                    "day_date": day_key,
                    "reason": reason,
                }
            )

    ranked = rank_rows(
        [{"user_id": r["user_id"], "total": r["total"]} for r in summary_rows]
    )
    rank_map = {int(r["user_id"]): r["rank"] for r in ranked}
    snapshot_rows = []
    for r in summary_rows:
        snapshot_rows.append(
            {
                "campaign_id": cid,
                "day_date": day_date.isoformat(),
                "user_id": r["user_id"],
                "rank": rank_map.get(r["user_id"], 0),
                "total": r["total"],
                "practice": r["practice"],
                "contribution": r["contribution"],
                "streak": r["streak"],
            }
        )
        r["rank"] = rank_map.get(r["user_id"], 0)

    if status_rows:
        db.sb_upsert("mary_daily_status", status_rows, "campaign_id,user_id,day_date")
    if snapshot_rows:
        db.sb_upsert("mary_daily_snapshots", snapshot_rows, "campaign_id,day_date,user_id", ignore=True)
    if new_badges:
        try:
            db.sb_insert("mary_badges", new_badges, ignore=True, on_conflict="campaign_id,user_id,badge_key")
        except Exception as exc:
            log_event("badges_insert_error", error=str(exc))

    day_badges = get_badges(cid, day_date)
    badge_draft = build_badge_draft(day_num, day_date, day_badges, lang="vi")
    maybe_send_admin_draft(campaign, day_date, "badges", badge_draft)

    reports_sent = 0
    if campaign.get("status") == "live" and summary_rows:
        existing_reports = db.sb_select_all(
            "mary_reports",
            {
                "campaign_id": f"eq.{cid}",
                "day_date": f"eq.{day_date.isoformat()}",
                "kind": "eq.student",
                "select": "user_id",
            },
        )
        sent_set = {int(r["user_id"]) for r in existing_reports}
        eligible = [
            r for r in summary_rows
            if r["user"].get("dm_started") and int(r["user_id"]) not in sent_set
        ]

        ai_map: dict[str, str] = {}
        if eligible:
            groups: dict[tuple, dict] = {}
            for r in eligible:
                cfg = ai.resolve_ai(int(r["user_id"]))
                if cfg.get("enabled") and cfg.get("key"):
                    student_lang = safe_lang(r["user"].get("lang"))
                    gkey = (cfg.get("key"), cfg.get("model"), cfg.get("base_url"), cfg.get("source"), student_lang)
                    groups.setdefault(gkey, {"cfg": cfg, "lang": student_lang, "items": []})["items"].append(r)
            ordered_groups = sorted(groups.values(), key=lambda g: -len(g["items"]))[:5]
            for group in ordered_groups:
                items = [
                    {
                        "user_id": r["user_id"],
                        "status": r["status"],
                        "day": day_num,
                        "bottleneck": r["user"].get("bottleneck"),
                        "points_today": sum(int(p.get("points", 0)) for p in r["day_points"]),
                        "evidence": r["evidence"],
                    }
                    for r in group["items"]
                ]
                try:
                    result = ai.ai_next_steps_batch(group["cfg"], items, group["lang"])
                    for it in group["items"]:
                        if str(it["user_id"]) in result:
                            ai_map[str(it["user_id"])] = result[str(it["user_id"])]
                except Exception as exc:
                    log_event("ai_next_steps_error", error=str(exc))

        badge_by_user: dict[int, list[dict]] = {}
        for b in day_badges:
            badge_by_user.setdefault(int(b["user_id"]), []).append(b)

        for r in eligible:
            uid = int(r["user_id"])
            user = r["user"]
            lang = safe_lang(user.get("lang"))
            name = (user.get("preferred_name") or user.get("display_name") or "bạn").strip()
            bottleneck = user.get("bottleneck") or "speak"
            nxt = ai_map.get(str(uid)) or next_step(day_num, bottleneck, lang)
            report_text = build_student_report(
                lang=lang,
                name=name,
                day_num=day_num,
                day_date=day_date,
                status=r["status"],
                evidence=r["evidence"],
                day_points=r["day_points"],
                total=r["total"],
                practice_total=r["practice"],
                contribution_total=r["contribution"],
                rank=r["rank"],
                badges=badge_by_user.get(uid, []),
                next_step=nxt,
                plan_missing=r["plan_missing"],
                current_streak=r["current_streak"],
                max_streak=r["streak"],
            )
            sent_ok = tg.send_msg(uid, report_text)
            db.sb_insert(
                "mary_reports",
                {
                    "campaign_id": cid,
                    "user_id": uid,
                    "day_date": day_date.isoformat(),
                    "kind": "student",
                },
                ignore=True,
                on_conflict="campaign_id,user_id,day_date,kind",
            )
            if sent_ok:
                reports_sent += 1

    final_sent = False
    if end and day_date == end:
        final_rows = leaderboard_rows(campaign, day_date)
        streaks = [{"display_name": r["display_name"], "streak": r.get("streak", 0)} for r in final_rows]
        all_badges = get_badges(cid)
        final_text = build_final_summary(
            campaign.get("group_title") or "",
            final_rows,
            streaks,
            all_badges,
            lang="vi",
        )
        final_sent = maybe_send_admin_draft(campaign, day_date, "final", final_text)
        db.sb_patch("mary_campaigns", {"id": f"eq.{cid}"}, {"closed": True})

    db.sb_insert(
        "mary_closed_days",
        {"campaign_id": cid, "day_date": day_date.isoformat(), "closed_at": now_iso},
        ignore=True,
        on_conflict="campaign_id,day_date",
    )
    return {
        "campaign_id": cid,
        "day_date": day_date.isoformat(),
        "members": len(members),
        "reports_sent": reports_sent,
        "badges_awarded": len(new_badges),
        "final_summary_sent": final_sent,
    }


def close_day(campaign: dict, day_date: date) -> dict:
    cid = int(campaign["id"])
    if is_day_closed(cid, day_date):
        return {"skipped": "already_closed", "campaign_id": cid, "day_date": day_date.isoformat()}
    lock_key = f"close:{cid}:{day_date.isoformat()}"
    if not db.claim_lock(lock_key, ttl_seconds=600):
        return {"skipped": "locked", "campaign_id": cid, "day_date": day_date.isoformat()}
    try:
        if is_day_closed(cid, day_date):
            return {"skipped": "already_closed", "campaign_id": cid, "day_date": day_date.isoformat()}
        fresh = get_campaign(cid) or campaign
        result = _close_day_impl(fresh, day_date)
        log_event("day_closed", **result)
        return result
    finally:
        db.release_lock(lock_key)


# ---------- deterministic summaries ----------

def rule_summary(lines: list[str], lang: str) -> str:
    header = t(lang, "dash.summary_rule_note")
    if not lines:
        return header + "\n—"
    shown = lines[:30]
    body = "\n".join(f"• {line[:220]}" for line in shown)
    if len(lines) > len(shown):
        body += f"\n… (+{len(lines) - len(shown)})"
    return header + "\n" + body


def day_title(campaign: dict, on_date: date | None = None) -> str:
    day = campaign_day(campaign, on_date)
    if day < 1:
        return "not_started"
    if day > 7:
        return "ended"
    return str(day)
