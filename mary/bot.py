import re
import time
from datetime import date, datetime

from . import ai, db, engine, tg
from .core import ADMIN_IDS, chunk_text, log_event, parse_date, utc_iso, vn_dt, vn_today
from .demo import run_demo_7_days
from .i18n import SUPPORTED_LANGS, lang_label, safe_lang, t
from .playbook import BOTTLENECK_ORDER, bottleneck_name, suggestion
from .report import (
    badge_name,
    build_badge_draft,
    build_badge_raw_check,
    build_final_summary,
    build_leaderboard_text,
    draft_keyboard,
)
from .scoring import BADGE_ORDER, classify_message, fold

HOUR_OPTIONS = [6, 7, 8, 12, 18, 20, 21, 22]


def _latest_campaign_or_end(campaign: dict) -> date:
    start = parse_date(campaign.get("start_date"))
    end = engine.campaign_end_date(campaign)
    today = vn_today()
    if not start or not end:
        return today
    if today < start:
        return start
    if today > end:
        return end
    return today


def _finish_result(chat_id: int, msg_id: int | None, text: str, keyboard: list | None = None) -> None:
    chunks = chunk_text(text or "", 3900)
    if len(chunks) == 1:
        if msg_id and tg.edit_msg(chat_id, msg_id, chunks[0], keyboard):
            return
        tg.send_msg(chat_id, chunks[0], keyboard)
        return
    edited = bool(msg_id and tg.edit_msg(chat_id, msg_id, chunks[0], None))
    if not edited:
        tg.send_msg(chat_id, chunks[0])
    for idx, part in enumerate(chunks[1:]):
        kb = keyboard if idx == len(chunks) - 2 else None
        tg.send_msg(chat_id, part, kb)


def _parse_hour(text: str) -> int | None:
    m = re.fullmatch(r"\s*(\d{1,2})(?::\d{2})?\s*", text or "")
    if not m:
        return None
    h = int(m.group(1))
    return h if 0 <= h <= 23 else None


def _hour_keyboard(lang: str, prefix: str, custom_cb: str) -> list:
    rows = []
    row = []
    for h in HOUR_OPTIONS:
        row.append(tg.btn(f"{h}:00", f"{prefix}:{h}"))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([tg.btn(t(lang, "ob.hour_custom"), custom_cb)])
    return rows


def _bottleneck_keyboard(lang: str, prefix: str) -> list:
    rows = []
    for key in BOTTLENECK_ORDER:
        rows.append([tg.btn(bottleneck_name(key, lang), f"{prefix}:{key}")])
    return rows


def _privacy_keyboard(lang: str) -> list:
    return [
        [
            tg.btn(t(lang, "lang.vi"), "ob:lang:vi"),
            tg.btn(t(lang, "lang.en"), "ob:lang:en"),
            tg.btn(t(lang, "lang.ru"), "ob:lang:ru"),
        ],
        [tg.btn(t(lang, "ob.agree"), "ob:agree")],
    ]


def _privacy_text(lang: str) -> str:
    return t(lang, "ob.privacy") + "\n\n" + t(lang, "ob.lang_prompt")


def _list_campaign_picker_keyboard(lang: str) -> list:
    rows = []
    for campaign in engine.list_campaigns(30):
        day = engine.campaign_day(campaign)
        if campaign.get("closed"):
            day_txt = "7/7"
        elif day < 1:
            day_txt = "0/7"
        else:
            day_txt = f"{min(day, 7)}/7"
        title = campaign.get("group_title") or str(campaign.get("group_chat_id"))
        rows.append([
            tg.btn(
                f"{'🚀' if campaign.get('status') == 'live' else '🧪'} {title} — {day_txt}",
                f"cd:{int(campaign['group_chat_id'])}",
            )
        ])
    return rows


def show_campaign_picker(uid: int, chat_id: int, lang: str | None = None) -> None:
    lang = lang or engine.user_lang(uid)
    try:
        rows = _list_campaign_picker_keyboard(lang)
    except Exception as exc:
        log_event("campaign_picker_error", error=str(exc))
        hint = "bảng mary_* chưa tồn tại — hãy chạy sql/little_mary.sql trên Supabase" if "mary_" in str(exc) else str(exc)[:200]
        tg.send_msg(chat_id, f"⚠️ Chưa đọc được dữ liệu chiến dịch.\n{hint}")
        return
    if not rows:
        tg.send_msg(
            chat_id,
            t(lang, "dash.no_campaign"),
            [[tg.btn(t(lang, "help_btn"), "help"), tg.btn(t(lang, "common.menu"), "menu")]],
        )
        return
    rows.append([tg.btn(t(lang, "help_btn"), "help")])
    tg.send_msg(chat_id, t(lang, "dash.pick_campaign"), rows)


def staff_dashboard(uid: int, chat_id: int, msg_id: int | None = None, lang: str | None = None) -> None:
    lang = lang or engine.user_lang(uid)
    _, campaign, _ = engine.get_session_campaign(uid)
    if not campaign:
        show_campaign_picker(uid, chat_id, lang=lang)
        return
    day = engine.campaign_day(campaign)
    if campaign.get("closed") or day > 7:
        day_line = t(lang, "dash.day_ended")
    elif day < 1:
        day_line = t(lang, "dash.not_started")
    else:
        day_line = t(lang, "dash.day", day=day)
        if engine.is_day_closed(int(campaign["id"]), vn_today()):
            day_line += "\n" + t(lang, "dash.day_closed", day=day)
    mode = t(lang, "dash.mode.live") if campaign.get("status") == "live" else t(lang, "dash.mode.sandbox")
    next_lines = [t(lang, "dash.next_title")]
    if not campaign.get("group_link"):
        next_lines.append(t(lang, "dash.next_link"))
    if not campaign.get("start_date"):
        next_lines.append(t(lang, "dash.next_start"))
    if campaign.get("status") == "sandbox" and not campaign.get("closed"):
        next_lines.append(t(lang, "dash.next_demo"))
        next_lines.append(t(lang, "dash.next_live"))
    if len(next_lines) == 1:
        next_lines.append(t(lang, "dash.next_ready"))
    text = "\n".join(
        [
            t(lang, "dash.title"),
            "",
            t(lang, "dash.campaign", title=campaign.get("group_title") or str(campaign.get("group_chat_id"))),
            day_line,
            t(lang, "dash.mode", mode=mode),
            t(lang, "dash.lang", lang=lang_label(lang)),
            "",
            *next_lines,
        ]
    )
    keyboard = [
        [tg.btn(t(lang, "dash.new_msgs"), "new_msgs"), tg.btn(t(lang, "dash.draft_badges"), "draft_badges")],
        [tg.btn(t(lang, "dash.leaderboard"), "leaderboard"), tg.btn(t(lang, "dash.appeals"), "appeals")],
    ]
    if campaign.get("status") == "sandbox" and not campaign.get("closed"):
        keyboard.append([tg.btn(t(lang, "dash.demo"), "demo")])
    keyboard.append([tg.btn(t(lang, "dash.settings"), "settings"), tg.btn(t(lang, "dash.pick_class"), "pick_class")])
    keyboard.append([tg.btn(t(lang, "help_btn"), "help")])
    if msg_id:
        if not tg.edit_msg(chat_id, msg_id, text, keyboard):
            tg.send_msg(chat_id, text, keyboard)
    else:
        tg.send_msg(chat_id, text, keyboard)


def student_dashboard(uid: int, chat_id: int, user: dict | None = None) -> None:
    user = user or engine.get_user(uid) or {}
    lang = safe_lang(user.get("lang"))
    name = (user.get("preferred_name") or user.get("display_name") or "bạn").strip()
    bottleneck = user.get("bottleneck") or "speak"
    hour = user.get("reminder_hour") if user.get("reminder_hour") is not None else 8
    text = t(
        lang,
        "stu.dashboard",
        name=name,
        bottleneck=bottleneck_name(bottleneck, lang),
        hour=hour,
        lang=lang_label(lang),
    )
    keyboard = [
        [tg.btn(t(lang, "stu.hour"), "stu_hour"), tg.btn(t(lang, "stu.bn"), "stu_bn")],
        [tg.btn(t(lang, "stu.lang"), "stu_lang"), tg.btn(t(lang, "stu.stats"), "stu_stats")],
        [tg.btn(t(lang, "stu.appeal"), "appeal_start")],
        [tg.btn(t(lang, "settings.ai_btn"), "ai_menu"), tg.btn(t(lang, "help_btn"), "help")],
    ]
    tg.send_msg(chat_id, text, keyboard)


def _settings_text(campaign: dict | None, uid: int) -> str:
    lang = engine.user_lang(uid)
    lines = [t(lang, "settings.title"), ""]
    if campaign:
        mode = t(lang, "dash.mode.live") if campaign.get("status") == "live" else t(lang, "dash.mode.sandbox")
        day = engine.campaign_day(campaign)
        day_txt = t(lang, "dash.day", day=day) if 1 <= day <= 7 else t(lang, "dash.not_started")
        lines += [
            t(lang, "settings.campaign", title=campaign.get("group_title") or str(campaign.get("group_chat_id"))),
            day_txt,
            t(lang, "settings.mode", mode=mode),
            t(lang, "settings.start_date", date=campaign.get("start_date") or "—"),
            t(lang, "settings.link", link=campaign.get("group_link") or t(lang, "common.not_set")),
        ]
    else:
        lines.append(t(lang, "settings.no_campaign"))
    lines.append(t(lang, "settings.lang", lang=lang_label(lang)))
    lines.append("")
    lines.append(t(lang, "settings.cron_hint"))
    return "\n".join(lines)


def show_settings(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    lang = engine.user_lang(uid)
    campaign = engine.get_selected_campaign(uid)
    text = _settings_text(campaign, uid)
    keyboard = [
        [
            tg.btn(t(lang, "lang.vi"), "set_lang:vi"),
            tg.btn(t(lang, "lang.en"), "set_lang:en"),
            tg.btn(t(lang, "lang.ru"), "set_lang:ru"),
        ]
    ]
    if campaign:
        mode_btn = t(lang, "settings.sandbox_btn") if campaign.get("status") == "live" else t(lang, "settings.live_btn")
        keyboard.append([tg.btn(mode_btn, "toggle_mode")])
        keyboard.append([
            tg.btn(t(lang, "settings.set_link_btn"), "set_link"),
            tg.btn(t(lang, "settings.set_start_btn"), "set_start"),
        ])
    keyboard.append([tg.btn(t(lang, "settings.ai_btn"), "ai_menu")])
    keyboard.append([tg.btn(t(lang, "help_btn"), "help"), tg.btn(t(lang, "common.back"), "menu")])
    if msg_id:
        if not tg.edit_msg(chat_id, msg_id, text, keyboard):
            tg.send_msg(chat_id, text, keyboard)
    else:
        tg.send_msg(chat_id, text, keyboard)


def show_ai_menu(uid: int, chat_id: int, msg_id: int | None = None) -> None:
    lang = engine.user_lang(uid)
    status = ai.ai_public_status(uid)
    if status["has_own"]:
        key_txt = t(lang, "ai.key_own")
    elif status["global_available"]:
        key_txt = t(lang, "ai.key_global")
    else:
        key_txt = t(lang, "ai.key_none")
    text = "\n".join(
        [
            t(lang, "ai.title"),
            "",
            t(lang, "ai.status", status=t(lang, "common.on") if status["enabled"] else t(lang, "common.off")),
            t(lang, "ai.key_status", key=key_txt),
            t(lang, "ai.model", model=status["model"]),
            "",
            t(lang, "ai.desc"),
            "",
            t(lang, "ai.private_key_note"),
        ]
    )
    toggle_label = t(lang, "ai.toggle_off") if status["enabled"] else t(lang, "ai.toggle_on")
    keyboard = [
        [tg.btn(toggle_label, "ai_toggle")],
        [tg.btn(t(lang, "ai.set_key_btn"), "ai_setkey")],
    ]
    if status["has_own"]:
        keyboard.append([tg.btn(t(lang, "ai.clear_key_btn"), "ai_clear")])
    keyboard.append([tg.btn(t(lang, "common.back"), "menu")])
    if msg_id:
        if not tg.edit_msg(chat_id, msg_id, text, keyboard):
            tg.send_msg(chat_id, text, keyboard)
    else:
        tg.send_msg(chat_id, text, keyboard)


# ---------- onboarding ----------

def send_privacy(chat_id: int, lang: str, msg_id: int | None = None) -> None:
    text = _privacy_text(lang)
    keyboard = _privacy_keyboard(lang)
    if msg_id:
        if not tg.edit_msg(chat_id, msg_id, text, keyboard):
            tg.send_msg(chat_id, text, keyboard)
    else:
        tg.send_msg(chat_id, text, keyboard)


def finish_onboarding(uid: int, chat_id: int, target_group: int | None = None) -> None:
    flow = engine.get_flow(uid) or {}
    payload = flow.get("payload") or {}
    target = target_group if target_group is not None else payload.get("campaign_group")
    engine.update_user(uid, {"onboarding_step": 5})
    engine.clear_flow(uid)

    campaign = None
    if target:
        campaign = engine.get_campaign_by_chat(int(target))
    if not campaign:
        campaigns = [c for c in engine.list_campaigns() if not c.get("closed")]
        if len(campaigns) == 1:
            campaign = campaigns[0]
        elif len(campaigns) > 1:
            user = engine.get_user(uid) or {}
            lang = safe_lang(user.get("lang"))
            tg.send_msg(
                chat_id,
                t(
                    lang,
                    "ob.done",
                    bottleneck=bottleneck_name(user.get("bottleneck") or "speak", lang),
                    hour=user.get("reminder_hour") if user.get("reminder_hour") is not None else 8,
                    lang=lang_label(lang),
                ),
            )
            rows = [[tg.btn(c.get("group_title") or str(c.get("group_chat_id")), f"join:{int(c['id'])}")] for c in campaigns]
            tg.send_msg(chat_id, t(lang, "ob.choose_campaign"), rows)
            return

    user = engine.get_user(uid) or {}
    lang = safe_lang(user.get("lang"))
    if campaign:
        engine.ensure_member(campaign["id"], uid)
    tg.send_msg(
        chat_id,
        t(
            lang,
            "ob.done",
            bottleneck=bottleneck_name(user.get("bottleneck") or "speak", lang),
            hour=user.get("reminder_hour") if user.get("reminder_hour") is not None else 8,
            lang=lang_label(lang),
        ),
    )
    if campaign:
        tg.send_msg(chat_id, t(lang, "ob.joined", title=campaign.get("group_title") or str(campaign.get("group_chat_id"))))
        student_dashboard(uid, chat_id, user)
    else:
        tg.send_msg(chat_id, t(lang, "ob.no_campaign"))


def handle_start(uid: int, chat_id: int, user_row: dict, payload: str, tg_user: dict, role: str | None = None) -> None:
    if role is None:
        role = engine.get_role(uid)
    if role:
        staff_dashboard(uid, chat_id, lang=safe_lang(user_row.get("lang")))
        return
    step = int(user_row.get("onboarding_step") or 0)
    if step >= 5:
        lang = safe_lang(user_row.get("lang"))
        joined_here = False
        if payload.startswith("join_"):
            token = payload[5:]
            if token.lstrip("-").isdigit():
                campaign = engine.get_campaign_by_chat(int(token))
                if campaign:
                    engine.ensure_member(campaign["id"], uid)
                    tg.send_msg(chat_id, t(lang, "ob.joined", title=campaign.get("group_title") or token))
                    joined_here = True
        if not joined_here and not engine.student_latest_campaign(uid):
            campaigns = [c for c in engine.list_campaigns() if not c.get("closed")]
            if len(campaigns) == 1:
                engine.ensure_member(campaigns[0]["id"], uid)
                tg.send_msg(chat_id, t(lang, "ob.joined", title=campaigns[0].get("group_title") or ""))
            elif len(campaigns) > 1:
                rows = [[tg.btn(c.get("group_title") or str(c.get("group_chat_id")), f"join:{int(c['id'])}")] for c in campaigns]
                tg.send_msg(chat_id, t(lang, "stu.join_pick"), rows)
                return
        student_dashboard(uid, chat_id, user_row)
        return

    if step == 0:
        lang = safe_lang(tg_user.get("language_code"))
        if lang != safe_lang(user_row.get("lang")):
            engine.update_user(uid, {"lang": lang})
            user_row["lang"] = lang
    lang = safe_lang(user_row.get("lang"))
    target = None
    if payload.startswith("join_"):
        token = payload[5:]
        if token.lstrip("-").isdigit():
            target = int(token)
    engine.set_flow(uid, "onboarding", {"campaign_group": target})
    engine.update_user(uid, {"onboarding_step": 1})
    send_privacy(chat_id, lang)


def _ask_name(chat_id: int, lang: str, msg_id: int | None = None) -> None:
    text = t(lang, "ob.ask_name")
    kb = [[tg.btn(t(lang, "ob.skip_name"), "ob:skip_name")]]
    if msg_id:
        if not tg.edit_msg(chat_id, msg_id, text, kb):
            tg.send_msg(chat_id, text, kb)
    else:
        tg.send_msg(chat_id, text, kb)


def _ask_bottleneck(chat_id: int, lang: str, msg_id: int | None = None) -> None:
    text = t(lang, "ob.ask_bottleneck")
    kb = _bottleneck_keyboard(lang, "ob:bn")
    if msg_id:
        if not tg.edit_msg(chat_id, msg_id, text, kb):
            tg.send_msg(chat_id, text, kb)
    else:
        tg.send_msg(chat_id, text, kb)


def _ask_hour(chat_id: int, lang: str, msg_id: int | None = None) -> None:
    text = t(lang, "ob.ask_hour")
    kb = _hour_keyboard(lang, "ob:hour", "ob:hour_custom")
    if msg_id:
        if not tg.edit_msg(chat_id, msg_id, text, kb):
            tg.send_msg(chat_id, text, kb)
    else:
        tg.send_msg(chat_id, text, kb)


# ---------- message routing ----------

def handle_group_message(msg: dict) -> None:
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    if not chat_id:
        return
    tg_user = msg.get("from") or {}
    if tg_user.get("is_bot"):
        return
    uid = int(tg_user["id"])
    user_row = engine.upsert_user(tg_user)
    title = chat.get("title") or str(chat_id)
    try:
        campaign = engine.ensure_campaign(int(chat_id), title, created_by=uid)
    except Exception as exc:
        log_event("ensure_campaign_error", chat_id=chat_id, error=str(exc))
        return
    text = (msg.get("text") or "").strip()
    if not text or text.startswith("/"):
        return
    row = engine.insert_group_message(campaign, int(chat_id), msg)
    if not row:
        return
    try:
        engine.score_message(row, campaign, user_row)
    except Exception as exc:
        log_event("score_message_error", message_id=row.get("id"), chat_id=chat_id, error=str(exc))


def _appeal_recheck(campaign_id: int, uid: int, text: str) -> str:
    try:
        rows = db.sb_select(
            "mary_messages",
            {
                "campaign_id": f"eq.{int(campaign_id)}",
                "user_id": f"eq.{int(uid)}",
                "select": "id,text,status,score,processed",
                "order": "id.desc",
                "limit": "50",
            },
        )
    except Exception:
        return "chưa đọc được log nhóm"
    needle = set(fold(text).split())
    best = None
    best_score = 0.0
    for row in rows:
        tokens = set(fold(row.get("text") or "").split())
        if not tokens or not needle:
            continue
        overlap = len(needle & tokens) / max(1, len(needle | tokens))
        if overlap > best_score:
            best_score = overlap
            best = row
    if best and best_score >= 0.45:
        flags = classify_message(best.get("text") or "")
        label = "rõ báo cáo thực hành" if flags.get("practice") else "chưa xác nhận rõ thực hành"
        return f"tìm thấy tin #{best.get('id')} trong log nhóm ({label}, trạng thái {best.get('status')}); điểm không tự đổi, chờ Mary xác nhận"
    return "chưa tìm thấy tin gốc khớp rõ trong log nhóm; chuyển Mary xem"


def _flow_text(msg: dict, user_row: dict, flow: dict, text: str) -> bool:
    uid = int(user_row["user_id"])
    chat_id = int(msg["chat"]["id"])
    message_id = int(msg["message_id"])
    lang = safe_lang(user_row.get("lang"))
    flow_name = flow.get("flow")
    payload = flow.get("payload") or {}

    if flow_name == "ai_key":
        if ai.save_user_key(uid, text):
            engine.clear_flow(uid)
            tg.delete_msg(chat_id, message_id)
            tg.send_msg(chat_id, t(lang, "ai.key_saved"))
        else:
            tg.send_msg(chat_id, t(lang, "ai.key_invalid"))
        return True

    if flow_name == "group_link":
        if engine.get_role(uid) != "admin":
            engine.clear_flow(uid)
            tg.send_msg(chat_id, t(lang, "common.no_permission"))
            return True
        link = text.strip()
        if not (link.startswith("https://t.me/") or link.startswith("http://t.me/")):
            tg.send_msg(chat_id, t(lang, "settings.invalid_link"))
            return True
        campaign_id = payload.get("campaign_id")
        if campaign_id:
            engine.update_campaign(int(campaign_id), {"group_link": link})
        engine.clear_flow(uid)
        tg.send_msg(chat_id, t(lang, "settings.set_link_done"))
        return True

    if flow_name == "custom_hour":
        hour = _parse_hour(text)
        if hour is None:
            tg.send_msg(chat_id, t(lang, "ob.invalid_hour"))
            return True
        target_group = payload.get("campaign_group") if payload.get("onboarding") else None
        engine.clear_flow(uid)
        engine.update_user(uid, {"reminder_hour": hour})
        step = int(user_row.get("onboarding_step") or 0)
        if step == 4:
            finish_onboarding(uid, chat_id, target_group=target_group)
        else:
            tg.send_msg(chat_id, t(lang, "stu.hour_updated", hour=hour))
            student_dashboard(uid, chat_id, engine.get_user(uid))
        return True

    if flow_name == "adjust_plan":
        clean = text.strip()
        if len(clean) < 5:
            tg.send_msg(chat_id, t(lang, "stu.plan_too_short"))
            return True
        campaign_id = payload.get("campaign_id")
        date_str = payload.get("date")
        if campaign_id and date_str:
            db.sb_upsert(
                "mary_plans",
                {
                    "campaign_id": int(campaign_id),
                    "user_id": uid,
                    "plan_date": date_str,
                    "mode": "adjust",
                    "text": clean[:1000],
                },
                "campaign_id,user_id,plan_date",
            )
            engine.clear_flow(uid)
            tg.send_msg(chat_id, t(lang, "stu.plan_saved_adjust", text=clean[:500]))
        else:
            engine.clear_flow(uid)
            tg.send_msg(chat_id, t(lang, "misc.unknown_action"))
        return True

    if flow_name == "appeal":
        campaign_id = payload.get("campaign_id")
        if not campaign_id:
            campaign = engine.student_latest_campaign(uid)
            campaign_id = campaign["id"] if campaign else None
        note = ""
        if campaign_id:
            note = _appeal_recheck(int(campaign_id), uid, text)
            rows = db.sb_insert(
                "mary_appeals",
                {
                    "campaign_id": int(campaign_id),
                    "user_id": uid,
                    "text": text[:2000],
                    "status": "pending",
                },
            )
            appeal_id = rows[0]["id"] if rows else "?"
        else:
            appeal_id = "?"
        engine.clear_flow(uid)
        tg.send_msg(chat_id, t(lang, "stu.appeal_received"))
        name = (user_row.get("preferred_name") or user_row.get("display_name") or str(uid)).strip()
        forwarded = text[:1500] + (f"\n\n🤖 Bot check: {note}" if note else "")
        for aid in sorted(engine.admin_ids()):
            alang = engine.user_lang(aid)
            tg.send_msg(aid, t(alang, "stu.appeal_staff_notify", name=name, appeal_id=appeal_id, text=forwarded))
        return True

    return False


def handle_private_message(msg: dict) -> None:
    tg_user = msg.get("from") or {}
    if tg_user.get("is_bot"):
        return
    uid = int(tg_user["id"])
    chat_id = int(msg["chat"]["id"])
    text = (msg.get("text") or "").strip()
    if not text:
        return
    pending_id = None
    started = time.monotonic()
    if text.startswith("/"):
        pending_id = tg.send_pending(chat_id, "⏳ Đang xử lý...")
    try:
        _handle_private_message_inner(msg, tg_user, uid, chat_id, text)
    finally:
        if pending_id:
            elapsed = time.monotonic() - started
            if elapsed < 0.6:
                time.sleep(0.6 - elapsed)
            tg.delete_msg(chat_id, pending_id)


def _handle_private_message_inner(msg: dict, tg_user: dict, uid: int, chat_id: int, text: str) -> None:
    user_row = engine.upsert_user(tg_user)
    if not user_row.get("dm_started"):
        engine.update_user(uid, {"dm_started": True})
        user_row["dm_started"] = True

    flow = engine.get_flow(uid)
    if flow and text.startswith("/"):
        engine.clear_flow(uid)
        flow = None
    if flow:
        if _flow_text(msg, user_row, flow, text):
            return

    if text.startswith("/"):
        parts = text.split(None, 1)
        cmd = parts[0].split("@")[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        lang = safe_lang(user_row.get("lang"))
        if cmd == "/start":
            handle_start(uid, chat_id, user_row, arg, tg_user)
            return
        if cmd == "/menu":
            if engine.get_role(uid):
                staff_dashboard(uid, chat_id, lang=lang)
            elif int(user_row.get("onboarding_step") or 0) >= 5:
                student_dashboard(uid, chat_id, user_row)
            else:
                handle_start(uid, chat_id, user_row, "", tg_user)
            return
        if cmd == "/settings":
            if engine.get_role(uid):
                show_settings(uid, chat_id)
            else:
                student_dashboard(uid, chat_id, user_row)
            return
        if cmd in ("/capquyen", "/xoaquyen", "/dsquyen"):
            handle_role_command(cmd, uid, chat_id, lang, msg, arg)
            return
        if cmd == "/demo":
            handle_demo_command(uid, chat_id, user_row)
            return
        if cmd == "/help":
            if engine.get_role(uid):
                staff_dashboard(uid, chat_id, lang=lang)
            else:
                handle_start(uid, chat_id, user_row, "", tg_user)
            return
        return

    role = engine.get_role(uid)
    lang = safe_lang(user_row.get("lang"))
    if role:
        _assistant_or_hint(uid, chat_id, user_row, text, is_teacher=True)
        return

    step = int(user_row.get("onboarding_step") or 0)
    if step == 0:
        handle_start(uid, chat_id, user_row, "", tg_user, role=None)
        return
    if step == 1:
        send_privacy(chat_id, lang)
        return
    if step == 2:
        engine.update_user(uid, {"preferred_name": text[:60], "onboarding_step": 3})
        user_row["preferred_name"] = text[:60]
        _ask_bottleneck(chat_id, lang)
        return
    if step == 3:
        _ask_bottleneck(chat_id, lang)
        return
    if step == 4:
        hour = _parse_hour(text)
        if hour is None:
            tg.send_msg(chat_id, t(lang, "ob.invalid_hour"))
            _ask_hour(chat_id, lang)
            return
        engine.update_user(uid, {"reminder_hour": hour, "onboarding_step": 5})
        finish_onboarding(uid, chat_id)
        return

    if step >= 5:
        _assistant_or_hint(uid, chat_id, user_row, text, is_teacher=False)


def _assistant_or_hint(uid: int, chat_id: int, user_row: dict, text: str, is_teacher: bool) -> None:
    lang = safe_lang(user_row.get("lang"))
    cfg = ai.resolve_ai(uid)
    if cfg.get("enabled"):
        if is_teacher:
            campaign = engine.get_selected_campaign(uid)
            if campaign:
                context = (
                    f"teacher, campaign={campaign.get('group_title')}, "
                    f"day={engine.campaign_day(campaign)}/7, mode={campaign.get('status')}"
                )
            else:
                context = "teacher, no campaign selected"
        else:
            campaign = engine.student_latest_campaign(uid)
            if campaign:
                context = (
                    f"student, name={user_row.get('preferred_name') or user_row.get('display_name')}, "
                    f"bottleneck={user_row.get('bottleneck')}, day={engine.campaign_day(campaign)}/7"
                )
            else:
                context = "student, no campaign yet"
        reply = ai.ai_assistant_reply(cfg, text, context, lang)
        if reply:
            tg.send_msg(chat_id, reply)
            return
        tg.send_msg(chat_id, t(lang, "ai.assistant_hint"))
        return
    if is_teacher:
        tg.send_msg(chat_id, t(lang, "misc.cmd_hint"))
    else:
        tg.send_msg(chat_id, t(lang, "stu.dm_guide"))


def handle_role_command(cmd: str, uid: int, chat_id: int, lang: str, msg: dict, arg: str) -> None:
    if cmd == "/dsquyen":
        if not engine.is_teacher(uid):
            tg.send_msg(chat_id, t(lang, "role.no_permission"))
            return
        lines = [t(lang, "role.list_title"), ""]
        for aid in sorted(ADMIN_IDS):
            lines.append(t(lang, "role.list_line", id=aid, role=t(lang, "role.admin_root")))
        rows = db.sb_select_all("user_roles", {"select": "user_id,role", "order": "role.asc"})
        for r in rows:
            if int(r["user_id"]) not in ADMIN_IDS:
                lines.append(t(lang, "role.list_line", id=r["user_id"], role=r.get("role") or "manager"))
        tg.send_msg(chat_id, "\n".join(lines))
        return

    if engine.get_role(uid) != "admin":
        tg.send_msg(chat_id, t(lang, "role.admin_only") if cmd in ("/capquyen", "/xoaquyen") else t(lang, "role.no_permission"))
        return

    target_id = None
    if arg.isdigit():
        target_id = int(arg)
    else:
        reply = msg.get("reply_to_message") or {}
        reply_from = reply.get("from") or {}
        if reply_from.get("id") and not reply_from.get("is_bot"):
            target_id = int(reply_from["id"])
    if not target_id:
        tg.send_msg(chat_id, t(lang, "role.grant_usage" if cmd == "/capquyen" else "role.revoke_usage"))
        return

    if cmd == "/capquyen":
        ok, code = engine.grant_manager(uid, target_id)
        if ok:
            tg.send_msg(chat_id, t(lang, "role.granted", id=target_id))
        else:
            tg.send_msg(chat_id, t(lang, f"role.{code}" if code in ("admin_only", "cannot_override_admin") else "role.no_permission"))
    else:
        ok, code = engine.revoke_role(uid, target_id)
        if ok:
            tg.send_msg(chat_id, t(lang, "role.revoked", id=target_id))
        else:
            tg.send_msg(chat_id, t(lang, f"role.{code}" if code in ("admin_only", "cannot_remove_admin") else "role.no_permission"))


def handle_demo_command(uid: int, chat_id: int, user_row: dict) -> None:
    lang = safe_lang(user_row.get("lang"))
    if not engine.is_teacher(uid):
        tg.send_msg(chat_id, t(lang, "common.no_permission"))
        return
    campaign = engine.get_selected_campaign(uid)
    if campaign and campaign.get("status") == "live":
        tg.send_msg(chat_id, t(lang, "demo.sandbox_only"))
        return
    lock_key = f"demo:{uid}"
    if not db.claim_lock(lock_key, ttl_seconds=120):
        tg.send_msg(chat_id, t(lang, "misc.locked"))
        return
    try:
        tg.send_msg(chat_id, t(lang, "demo.running"))
        text = run_demo_7_days(lang)
        tg.send_msg(chat_id, text, [[tg.btn(t(lang, "common.menu"), "menu")]])
    finally:
        db.release_lock(lock_key)


# ---------- callbacks ----------

def _is_valid_member_campaign(uid: int, campaign_id: int) -> dict | None:
    campaign = engine.get_campaign(campaign_id)
    return campaign


def handle_callback(cb: dict) -> None:
    cb_id = cb.get("id")
    data = cb.get("data") or ""
    tg_user = cb.get("from") or {}
    uid = int(tg_user["id"])
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    msg_id = msg.get("message_id")
    if not chat_id:
        tg.answer_cb(cb_id)
        return
    chat_id = int(chat_id)
    user_row = engine.upsert_user(tg_user)
    if not user_row.get("dm_started"):
        engine.update_user(uid, {"dm_started": True})
        user_row["dm_started"] = True
    lang = safe_lang(user_row.get("lang"))
    parts = data.split(":")
    head = parts[0] if parts else ""

    try:
        if head == "ob":
            handle_onboarding_callback(cb, uid, chat_id, msg_id, user_row, parts)
            return
        if head == "plan":
            handle_plan_callback(cb, uid, chat_id, msg_id, user_row, parts)
            return
        if head == "stu_hour":
            tg.answer_cb(cb_id)
            kb = _hour_keyboard(lang, "stu_hour_set", "stu_hour_custom")
            kb.append([tg.btn(t(lang, "common.back"), "menu")])
            tg.send_msg(chat_id, t(lang, "stu.set_hour"), kb)
            return
        if head == "stu_hour_set":
            h = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
            if h is None or not (0 <= h <= 23):
                tg.answer_cb(cb_id, t(lang, "ob.invalid_hour"), alert=True)
                return
            engine.update_user(uid, {"reminder_hour": h})
            tg.answer_cb(cb_id, t(lang, "stu.hour_updated", hour=h))
            tg.send_msg(chat_id, t(lang, "stu.hour_updated", hour=h), [[tg.btn(t(lang, "common.menu"), "menu")]])
            return
        if head == "stu_hour_custom":
            tg.answer_cb(cb_id)
            engine.set_flow(uid, "custom_hour", {"onboarding": False})
            tg.send_msg(chat_id, t(lang, "ob.hour_custom_prompt"))
            return
        if head == "stu_bn":
            tg.answer_cb(cb_id)
            kb = _bottleneck_keyboard(lang, "stu_bn_set")
            kb.append([tg.btn(t(lang, "common.back"), "menu")])
            tg.send_msg(chat_id, t(lang, "stu.set_bn"), kb)
            return
        if head == "stu_bn_set":
            key = parts[1] if len(parts) > 1 else ""
            if key not in BOTTLENECK_ORDER:
                tg.answer_cb(cb_id, t(lang, "misc.invalid_data"), alert=True)
                return
            engine.update_user(uid, {"bottleneck": key})
            text = t(lang, "stu.bn_updated", bottleneck=bottleneck_name(key, lang))
            tg.answer_cb(cb_id, text)
            tg.send_msg(chat_id, text, [[tg.btn(t(lang, "common.menu"), "menu")]])
            return
        if head == "stu_lang":
            tg.answer_cb(cb_id)
            kb = [
                [
                    tg.btn(t(lang, "lang.vi"), "set_lang:vi"),
                    tg.btn(t(lang, "lang.en"), "set_lang:en"),
                    tg.btn(t(lang, "lang.ru"), "set_lang:ru"),
                ],
                [tg.btn(t(lang, "common.back"), "menu")],
            ]
            tg.send_msg(chat_id, t(lang, "stu.set_lang"), kb)
            return
        if head == "stu_stats":
            tg.answer_cb(cb_id)
            show_student_stats(uid, chat_id, user_row)
            return
        if head == "join":
            if engine.is_teacher(uid):
                tg.answer_cb(cb_id, t(lang, "dash.not_teacher"), alert=True)
                return
            campaign = _is_valid_member_campaign(uid, int(parts[1])) if len(parts) > 1 and parts[1].isdigit() else None
            if not campaign:
                tg.answer_cb(cb_id, t(lang, "misc.unknown_action"), alert=True)
                return
            engine.ensure_member(campaign["id"], uid)
            tg.answer_cb(cb_id, t(lang, "ob.joined", title=campaign.get("group_title") or ""))
            tg.send_msg(chat_id, t(lang, "ob.joined", title=campaign.get("group_title") or str(campaign.get("group_chat_id"))))
            student_dashboard(uid, chat_id, engine.get_user(uid))
            return
        if head == "appeal_start":
            tg.answer_cb(cb_id)
            campaign = engine.student_latest_campaign(uid)
            engine.set_flow(uid, "appeal", {"campaign_id": campaign["id"] if campaign else None})
            tg.send_msg(chat_id, t(lang, "stu.appeal_prompt"))
            return
        if head == "set_lang":
            code = parts[1] if len(parts) > 1 else ""
            if code not in SUPPORTED_LANGS:
                tg.answer_cb(cb_id, t(lang, "misc.invalid_data"), alert=True)
                return
            engine.update_user(uid, {"lang": code})
            new_lang = code
            tg.answer_cb(cb_id, t(new_lang, "stu.lang_updated"))
            fresh = engine.get_user(uid) or {**user_row, "lang": new_lang}
            role = engine.get_role(uid)
            if role:
                show_settings(uid, chat_id)
            else:
                step = int(fresh.get("onboarding_step") or 0)
                if step >= 5:
                    student_dashboard(uid, chat_id, fresh)
                elif step == 1:
                    send_privacy(chat_id, new_lang)
                elif step == 2:
                    _ask_name(chat_id, new_lang)
                elif step == 3:
                    _ask_bottleneck(chat_id, new_lang)
                elif step == 4:
                    _ask_hour(chat_id, new_lang)
            return
        if head in ("ai_menu", "ai_toggle", "ai_setkey", "ai_clear"):
            handle_ai_callback(cb, uid, chat_id, msg_id, user_row, head)
            return
        if head == "menu":
            tg.answer_cb(cb_id)
            role = engine.get_role(uid)
            if role:
                staff_dashboard(uid, chat_id)
            else:
                fresh = engine.get_user(uid) or user_row
                if int(fresh.get("onboarding_step") or 0) >= 5:
                    student_dashboard(uid, chat_id, fresh)
                else:
                    handle_start(uid, chat_id, fresh, "", tg_user)
            return
        if head == "open_group_hint":
            tg.answer_cb(cb_id, t(lang, "settings.set_link_prompt"), alert=True)
            return
        if head == "help":
            tg.answer_cb(cb_id)
            is_teacher = engine.is_teacher(uid)
            text = t(lang, "help_title") + "\n\n" + t(lang, "help_body" if is_teacher else "help_student")
            kb = [[tg.btn(t(lang, "common.back"), "menu")]]
            if is_teacher and msg_id:
                tg.edit_msg(chat_id, msg_id, text, kb)
            else:
                tg.send_msg(chat_id, text, kb)
            return

        # ---------- staff-only callbacks ----------
        if not engine.is_teacher(uid):
            tg.answer_cb(cb_id, t(lang, "dash.not_teacher"), alert=True)
            return

        if head == "pick_class":
            tg.answer_cb(cb_id)
            show_campaign_picker(uid, chat_id)
            return
        if head == "cd":
            if len(parts) < 2 or not parts[1].lstrip("-").isdigit():
                tg.answer_cb(cb_id, t(lang, "misc.invalid_data"), alert=True)
                return
            campaign = engine.get_campaign_by_chat(int(parts[1]))
            if not campaign:
                tg.answer_cb(cb_id, t(lang, "misc.unknown_action"), alert=True)
                return
            engine.select_campaign(uid, campaign)
            tg.answer_cb(cb_id)
            staff_dashboard(uid, chat_id, msg_id)
            return
        if head == "new_msgs":
            handle_new_messages(cb, uid, chat_id, msg_id, user_row)
            return
        if head == "draft_badges":
            handle_draft_badges(cb, uid, chat_id, msg_id, user_row)
            return
        if head == "leaderboard":
            handle_leaderboard(cb, uid, chat_id, msg_id, user_row)
            return
        if head == "appeals":
            handle_appeals(cb, uid, chat_id, msg_id, user_row)
            return
        if head == "appeal_ok":
            if len(parts) < 2 or not parts[1].isdigit():
                tg.answer_cb(cb_id, t(lang, "misc.invalid_data"), alert=True)
                return
            db.sb_patch(
                "mary_appeals",
                {"id": f"eq.{int(parts[1])}"},
                {"status": "resolved", "resolved_by": uid, "resolved_at": utc_iso()},
            )
            tg.answer_cb(cb_id, t(lang, "appeal.resolved"))
            return
        if head == "demo":
            handle_demo_callback(cb, uid, chat_id, msg_id, user_row)
            return
        if head == "settings":
            tg.answer_cb(cb_id)
            show_settings(uid, chat_id, msg_id)
            return
        if head == "toggle_mode":
            handle_toggle_mode(cb, uid, chat_id, msg_id, user_row)
            return
        if head == "confirm_mode":
            handle_confirm_mode(cb, uid, chat_id, user_row, parts)
            return
        if head == "set_link":
            if engine.get_role(uid) != "admin":
                tg.answer_cb(cb_id, t(lang, "settings.admin_only"), alert=True)
                return
            campaign = engine.get_selected_campaign(uid)
            if not campaign:
                tg.answer_cb(cb_id, t(lang, "misc.no_campaign_selected"), alert=True)
                return
            engine.set_flow(uid, "group_link", {"campaign_id": int(campaign["id"])})
            tg.answer_cb(cb_id)
            tg.send_msg(chat_id, t(lang, "settings.set_link_prompt"))
            return
        if head == "set_start":
            if engine.get_role(uid) != "admin":
                tg.answer_cb(cb_id, t(lang, "settings.admin_only"), alert=True)
                return
            campaign = engine.get_selected_campaign(uid)
            if not campaign:
                tg.answer_cb(cb_id, t(lang, "misc.no_campaign_selected"), alert=True)
                return
            if engine.has_closed_days(int(campaign["id"])):
                tg.answer_cb(cb_id, t(lang, "settings.start_blocked"), alert=True)
                return
            tg.answer_cb(cb_id)
            text = t(lang, "settings.confirm_start", date=vn_today().isoformat())
            kb = [
                [tg.btn(t(lang, "settings.confirm_btn"), f"confirm_start:{int(campaign['id'])}")],
                [tg.btn(t(lang, "common.cancel"), "menu")],
            ]
            tg.send_msg(chat_id, text, kb)
            return
        if head == "confirm_start":
            if engine.get_role(uid) != "admin":
                tg.answer_cb(cb_id, t(lang, "settings.admin_only"), alert=True)
                return
            cid = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
            campaign = engine.get_campaign(cid) if cid else None
            if not campaign:
                tg.answer_cb(cb_id, t(lang, "misc.unknown_action"), alert=True)
                return
            if engine.has_closed_days(cid):
                tg.answer_cb(cb_id, t(lang, "settings.start_blocked"), alert=True)
                return
            engine.update_campaign(cid, {"start_date": vn_today().isoformat(), "closed": False})
            tg.answer_cb(cb_id, t(lang, "settings.start_done", date=vn_today().isoformat()))
            show_settings(uid, chat_id)
            return
        if head in ("copy_draft", "raw_draft", "approve_draft"):
            handle_draft_action(cb, uid, chat_id, msg_id, user_row, parts)
            return
    except Exception as exc:
        log_event("callback_error", data=data, user_id=uid, error=str(exc))
        try:
            tg.answer_cb(cb_id, t(lang, "common.error"), alert=True)
        except Exception:
            pass


def handle_onboarding_callback(cb: dict, uid: int, chat_id: int, msg_id: int | None, user_row: dict, parts: list) -> None:
    lang = safe_lang(user_row.get("lang"))
    if len(parts) < 2:
        tg.answer_cb(cb["id"], t(lang, "misc.unknown_action"), alert=True)
        return
    action = parts[1]
    if int(user_row.get("onboarding_step") or 0) >= 5:
        if action == "lang" and len(parts) >= 3 and parts[2] in SUPPORTED_LANGS:
            engine.update_user(uid, {"lang": parts[2]})
            tg.answer_cb(cb["id"], t(parts[2], "stu.lang_updated"))
            student_dashboard(uid, chat_id, engine.get_user(uid))
        else:
            tg.answer_cb(cb["id"], t(lang, "misc.unknown_action"))
        return
    if action == "lang" and len(parts) >= 3:
        code = parts[2]
        if code not in SUPPORTED_LANGS:
            tg.answer_cb(cb["id"], t(lang, "misc.invalid_data"), alert=True)
            return
        engine.update_user(uid, {"lang": code})
        new_lang = code
        tg.answer_cb(cb["id"])
        step = int(user_row.get("onboarding_step") or 0)
        if step == 1:
            send_privacy(chat_id, new_lang, msg_id)
        elif step == 2:
            _ask_name(chat_id, new_lang, msg_id)
        elif step == 3:
            _ask_bottleneck(chat_id, new_lang, msg_id)
        elif step == 4:
            _ask_hour(chat_id, new_lang, msg_id)
        else:
            send_privacy(chat_id, new_lang, msg_id)
        return
    if action == "agree":
        engine.update_user(uid, {"onboarding_step": 2})
        tg.answer_cb(cb["id"])
        _ask_name(chat_id, lang, msg_id)
        return
    if action == "skip_name":
        engine.update_user(uid, {"preferred_name": None, "onboarding_step": 3})
        tg.answer_cb(cb["id"])
        _ask_bottleneck(chat_id, lang, msg_id)
        return
    if action == "bn" and len(parts) >= 3:
        key = parts[2]
        if key not in BOTTLENECK_ORDER:
            tg.answer_cb(cb["id"], t(lang, "misc.invalid_data"), alert=True)
            return
        engine.update_user(uid, {"bottleneck": key, "onboarding_step": 4})
        tg.answer_cb(cb["id"])
        _ask_hour(chat_id, lang, msg_id)
        return
    if action == "hour" and len(parts) >= 3:
        h = int(parts[2]) if parts[2].isdigit() else None
        if h is None or not (0 <= h <= 23):
            tg.answer_cb(cb["id"], t(lang, "ob.invalid_hour"), alert=True)
            return
        engine.update_user(uid, {"reminder_hour": h, "onboarding_step": 5})
        tg.answer_cb(cb["id"])
        flow_now = engine.get_flow(uid) or {}
        target = (flow_now.get("payload") or {}).get("campaign_group")
        finish_onboarding(uid, chat_id, target_group=target)
        return
    if action == "hour_custom":
        tg.answer_cb(cb["id"])
        current_flow = engine.get_flow(uid) or {}
        payload = current_flow.get("payload") or {}
        engine.set_flow(uid, "custom_hour", {"onboarding": True, "campaign_group": payload.get("campaign_group")})
        tg.send_msg(chat_id, t(lang, "ob.hour_custom_prompt"))
        return
    tg.answer_cb(cb["id"], t(lang, "misc.unknown_action"), alert=True)


def handle_plan_callback(cb: dict, uid: int, chat_id: int, msg_id: int | None, user_row: dict, parts: list) -> None:
    lang = safe_lang(user_row.get("lang"))
    if len(parts) < 4:
        tg.answer_cb(cb["id"], t(lang, "misc.unknown_action"), alert=True)
        return
    mode = parts[1]
    cid = int(parts[2]) if parts[2].isdigit() else None
    date_str = parts[3]
    today_str = vn_today().isoformat()
    campaign = engine.get_campaign(cid) if cid else None
    if not campaign or date_str != today_str or mode not in ("playbook", "adjust"):
        tg.answer_cb(cb["id"], t(lang, "misc.unknown_action"), alert=True)
        return
    day = engine.campaign_day(campaign, parse_date(date_str) or vn_today())
    if not (1 <= day <= 7) or campaign.get("closed"):
        tg.answer_cb(cb["id"], t(lang, "dash.campaign_closed"), alert=True)
        return
    engine.ensure_member(campaign["id"], uid)
    if mode == "playbook":
        db.sb_upsert(
            "mary_plans",
            {
                "campaign_id": int(campaign["id"]),
                "user_id": uid,
                "plan_date": date_str,
                "mode": "playbook",
                "text": "playbook",
            },
            "campaign_id,user_id,plan_date",
        )
        saved = t(lang, "stu.plan_saved_playbook", day=day)
        tg.answer_cb(cb["id"], saved)
        original = (cb.get("message") or {}).get("text") or ""
        if msg_id:
            tg.edit_msg(chat_id, msg_id, (original + "\n\n" + saved).strip() if original else saved)
        else:
            tg.send_msg(chat_id, saved)
        return
    engine.set_flow(uid, "adjust_plan", {"campaign_id": int(campaign["id"]), "date": date_str})
    tg.answer_cb(cb["id"])
    tg.send_msg(chat_id, t(lang, "stu.plan_adjust_prompt"))


def show_student_stats(uid: int, chat_id: int, user_row: dict) -> None:
    lang = safe_lang(user_row.get("lang"))
    campaign = engine.student_latest_campaign(uid)
    if not campaign:
        tg.send_msg(chat_id, t(lang, "stu.no_points"))
        return
    s = engine.student_summary(campaign, uid)
    badge_names = ", ".join(badge_name(lang, b.get("badge_key", "")) for b in s["badges"]) or t(lang, "badge.no_badges_list")
    text = t(
        lang,
        "stu.echo_stats",
        total=s["total"],
        practice=s["practice"],
        contribution=s["contribution"],
        streak=s["max_streak"],
        rank=s["rank"] if s["rank"] else "—",
        badges=badge_names,
    )
    tg.send_msg(chat_id, text, [[tg.btn(t(lang, "common.menu"), "menu")]])


def handle_ai_callback(cb: dict, uid: int, chat_id: int, msg_id: int | None, user_row: dict, head: str) -> None:
    lang = safe_lang(user_row.get("lang"))
    cb_id = cb.get("id")
    if head == "ai_menu":
        tg.answer_cb(cb_id)
        show_ai_menu(uid, chat_id, msg_id)
        return
    if head == "ai_toggle":
        status = ai.ai_public_status(uid)
        if not status["enabled"]:
            if not status["has_own"] and not status["global_available"]:
                tg.answer_cb(cb_id, t(lang, "ai.key_required"), alert=True)
                return
            ai.set_ai_enabled(uid, True)
            tg.answer_cb(cb_id, t(lang, "ai.enabled"))
        else:
            ai.set_ai_enabled(uid, False)
            tg.answer_cb(cb_id, t(lang, "ai.disabled"))
        show_ai_menu(uid, chat_id, msg_id)
        return
    if head == "ai_setkey":
        tg.answer_cb(cb_id)
        engine.set_flow(uid, "ai_key")
        tg.send_msg(chat_id, t(lang, "ai.set_key_prompt") + "\n\n" + t(lang, "ai.private_key_note"))
        return
    if head == "ai_clear":
        ai.clear_user_key(uid)
        tg.answer_cb(cb_id, t(lang, "ai.key_deleted"))
        show_ai_menu(uid, chat_id, msg_id)
        return


def handle_new_messages(cb: dict, uid: int, chat_id: int, msg_id: int | None, user_row: dict) -> None:
    lang = safe_lang(user_row.get("lang"))
    cb_id = cb.get("id")
    lock_key = f"newmsgs:{uid}"
    if not db.claim_lock(lock_key, ttl_seconds=120):
        tg.answer_cb(cb_id, t(lang, "misc.locked"))
        return
    try:
        tg.answer_cb(cb_id, t(lang, "common.busy"))
        if msg_id:
            tg.edit_msg(chat_id, msg_id, t(lang, "common.loading_summary"))
        campaign = engine.get_selected_campaign(uid)
        if not campaign:
            _finish_result(chat_id, msg_id, t(lang, "misc.no_campaign_selected"), [[tg.btn(t(lang, "dash.pick_class"), "pick_class")]])
            return
        last_view = db.sb_select_one(
            "view_history",
            {
                "teacher_id": f"eq.{uid}",
                "chat_id": f"eq.{int(campaign['group_chat_id'])}",
                "select": "to_time",
                "order": "id.desc",
            },
        )
        last_viewed = last_view.get("to_time") if last_view else None
        params = {
            "campaign_id": f"eq.{int(campaign['id'])}",
            "select": "id,user_id,text,sent_at",
            "order": "id.asc",
            "limit": "100",
        }
        if last_viewed:
            params["sent_at"] = f"gt.{last_viewed}"
        msgs = db.sb_select("mary_messages", params)
        if not msgs:
            _finish_result(
                chat_id,
                msg_id,
                t(lang, "dash.no_new_msgs"),
                [
                    [tg.btn(t(lang, "dash.new_msgs"), "new_msgs")],
                    [tg.btn(t(lang, "common.menu"), "menu")],
                ],
            )
            return
        uids = sorted({int(m["user_id"]) for m in msgs if m.get("user_id")})
        users = db.sb_select_all("mary_users", {"user_id": f"in.({','.join(map(str, uids))})", "select": "user_id,display_name"})
        names = {int(u["user_id"]): u.get("display_name") or "—" for u in users}
        lines = []
        for m in msgs:
            dt = vn_dt(m.get("sent_at"))
            lines.append(f"[{dt.strftime('%d/%m %H:%M')}] {names.get(int(m['user_id']), '—')}: {(m.get('text') or '')[:300]}")
        cfg = ai.resolve_ai(uid)
        summary = None
        if cfg.get("enabled"):
            summary = ai.ai_summarize(cfg, campaign.get("group_title") or "", lines, lang)
        if summary:
            body = t(lang, "dash.summary_ai_note") + "\n" + summary
        else:
            prefix = t(lang, "dash.summary_ai_fallback") + "\n" if (cfg.get("enabled") and not summary) else ""
            body = prefix + engine.rule_summary(lines, lang)
        text = t(lang, "dash.summary_title", count=len(msgs), title=campaign.get("group_title") or "") + "\n\n" + body
        try:
            db.sb_insert(
                "view_history",
                {
                    "teacher_id": uid,
                    "chat_id": int(campaign["group_chat_id"]),
                    "from_time": msgs[0].get("sent_at"),
                    "to_time": msgs[-1].get("sent_at"),
                    "summary_text": text[:8000],
                },
            )
        except Exception as exc:
            log_event("view_history_error", error=str(exc))
        db.sb_patch(
            "teacher_sessions",
            {"teacher_id": f"eq.{uid}"},
            {"last_viewed_at": msgs[-1].get("sent_at"), "updated_at": utc_iso()},
        )
        _finish_result(chat_id, msg_id, text[:8000], [[tg.btn(t(lang, "common.menu"), "menu")]])
    finally:
        db.release_lock(lock_key)


def handle_draft_badges(cb: dict, uid: int, chat_id: int, msg_id: int | None, user_row: dict) -> None:
    lang = safe_lang(user_row.get("lang"))
    cb_id = cb.get("id")
    tg.answer_cb(cb_id, t(lang, "common.busy"))
    if msg_id:
        tg.edit_msg(chat_id, msg_id, t(lang, "common.processing"))
    campaign = engine.get_selected_campaign(uid)
    if not campaign:
        _finish_result(chat_id, msg_id, t(lang, "misc.no_campaign_selected"), [[tg.btn(t(lang, "dash.pick_class"), "pick_class")]])
        return
    target = _latest_campaign_or_end(campaign)
    try:
        text = engine.get_draft(campaign, target, "badges")
    except Exception as exc:
        log_event("draft_badges_error", error=str(exc))
        text = t(lang, "badge.no_draft")
    if not engine.is_day_closed(int(campaign["id"]), target):
        text = text + "\n\n" + t(lang, "badge.draft_preview_note")
    cid = int(campaign["id"])
    date_str = target.isoformat()
    keyboard = draft_keyboard(lang, cid, "badges", target, date_str)
    keyboard.append([tg.btn(t(lang, "common.menu"), "menu")])
    _finish_result(chat_id, msg_id, text, keyboard)


def handle_leaderboard(cb: dict, uid: int, chat_id: int, msg_id: int | None, user_row: dict) -> None:
    lang = safe_lang(user_row.get("lang"))
    cb_id = cb.get("id")
    tg.answer_cb(cb_id, t(lang, "common.busy"))
    if msg_id:
        tg.edit_msg(chat_id, msg_id, t(lang, "common.processing"))
    campaign = engine.get_selected_campaign(uid)
    if not campaign:
        _finish_result(chat_id, msg_id, t(lang, "misc.no_campaign_selected"), [[tg.btn(t(lang, "dash.pick_class"), "pick_class")]])
        return
    target = _latest_campaign_or_end(campaign)
    rows = engine.leaderboard_rows(campaign, target)
    title = f"{t(lang, 'badge.leaderboard_title')} — {target.isoformat()}"
    text = build_leaderboard_text(title, rows, lang)
    text += "\n\n" + t(lang, "settings.cron_hint")
    _finish_result(chat_id, msg_id, text, [[tg.btn(t(lang, "common.menu"), "menu")]])


def handle_appeals(cb: dict, uid: int, chat_id: int, msg_id: int | None, user_row: dict) -> None:
    lang = safe_lang(user_row.get("lang"))
    cb_id = cb.get("id")
    tg.answer_cb(cb_id, t(lang, "common.busy"))
    if msg_id:
        tg.edit_msg(chat_id, msg_id, t(lang, "common.processing"))
    campaign = engine.get_selected_campaign(uid)
    if not campaign:
        _finish_result(chat_id, msg_id, t(lang, "misc.no_campaign_selected"), [[tg.btn(t(lang, "dash.pick_class"), "pick_class")]])
        return
    rows = db.sb_select(
        "mary_appeals",
        {
            "campaign_id": f"eq.{int(campaign['id'])}",
            "status": "eq.pending",
            "order": "id.asc",
            "limit": "20",
        },
    )
    if not rows:
        _finish_result(chat_id, msg_id, t(lang, "appeal.none"), [[tg.btn(t(lang, "common.menu"), "menu")]])
        return
    uids = sorted({int(r["user_id"]) for r in rows})
    users = db.sb_select_all("mary_users", {"user_id": f"in.({','.join(map(str, uids))})", "select": "user_id,display_name"})
    names = {int(u["user_id"]): u.get("display_name") or "—" for u in users}
    lines = [t(lang, "appeal.title"), ""]
    keyboard = []
    for r in rows:
        date_txt = str(r.get("created_at") or "")[:16].replace("T", " ")
        lines.append(
            t(
                lang,
                "appeal.line",
                id=r["id"],
                name=names.get(int(r["user_id"]), "—"),
                date=date_txt,
                text=(r.get("text") or "")[:800],
            )
        )
        lines.append("")
        keyboard.append([tg.btn(f"{t(lang, 'appeal.resolve_btn')} #{r['id']}", f"appeal_ok:{r['id']}")])
    keyboard.append([tg.btn(t(lang, "common.menu"), "menu")])
    _finish_result(chat_id, msg_id, "\n".join(lines), keyboard)


def handle_demo_callback(cb: dict, uid: int, chat_id: int, msg_id: int | None, user_row: dict) -> None:
    lang = safe_lang(user_row.get("lang"))
    cb_id = cb.get("id")
    campaign = engine.get_selected_campaign(uid)
    if campaign and campaign.get("status") == "live":
        tg.answer_cb(cb_id, t(lang, "demo.sandbox_only"), alert=True)
        return
    lock_key = f"demo:{uid}"
    if not db.claim_lock(lock_key, ttl_seconds=120):
        tg.answer_cb(cb_id, t(lang, "misc.locked"))
        return
    try:
        tg.answer_cb(cb_id, t(lang, "demo.running"))
        if msg_id:
            tg.edit_msg(chat_id, msg_id, t(lang, "demo.running"))
        try:
            text = run_demo_7_days(lang)
        except Exception as exc:
            log_event("demo_error", error=str(exc))
            text = t(lang, "common.error")
        _finish_result(chat_id, msg_id, text, [[tg.btn(t(lang, "common.menu"), "menu")]])
    finally:
        db.release_lock(lock_key)


def handle_toggle_mode(cb: dict, uid: int, chat_id: int, msg_id: int | None, user_row: dict) -> None:
    lang = safe_lang(user_row.get("lang"))
    cb_id = cb.get("id")
    if engine.get_role(uid) != "admin":
        tg.answer_cb(cb_id, t(lang, "settings.admin_only"), alert=True)
        return
    campaign = engine.get_selected_campaign(uid)
    if not campaign:
        tg.answer_cb(cb_id, t(lang, "misc.no_campaign_selected"), alert=True)
        return
    target = "sandbox" if campaign.get("status") == "live" else "live"
    cid = int(campaign["id"])
    title = campaign.get("group_title") or str(campaign.get("group_chat_id"))
    text = t(lang, "settings.confirm_live" if target == "live" else "settings.confirm_sandbox", title=title)
    kb = [
        [tg.btn(t(lang, "settings.confirm_btn"), f"confirm_mode:{cid}:{target}")],
        [tg.btn(t(lang, "common.cancel"), "settings")],
    ]
    tg.answer_cb(cb_id)
    if msg_id:
        tg.edit_msg(chat_id, msg_id, text, kb)
    else:
        tg.send_msg(chat_id, text, kb)


def handle_confirm_mode(cb: dict, uid: int, chat_id: int, user_row: dict, parts: list) -> None:
    lang = safe_lang(user_row.get("lang"))
    cb_id = cb.get("id")
    if engine.get_role(uid) != "admin":
        tg.answer_cb(cb_id, t(lang, "settings.admin_only"), alert=True)
        return
    if len(parts) < 3 or not parts[1].isdigit() or parts[2] not in ("live", "sandbox"):
        tg.answer_cb(cb_id, t(lang, "misc.invalid_data"), alert=True)
        return
    cid = int(parts[1])
    target = parts[2]
    campaign = engine.get_campaign(cid)
    if not campaign:
        tg.answer_cb(cb_id, t(lang, "misc.unknown_action"), alert=True)
        return
    engine.update_campaign(cid, {"status": target})
    done = t(lang, "settings.mode_live_done" if target == "live" else "settings.mode_sandbox_done")
    tg.answer_cb(cb_id, done)
    tg.send_msg(chat_id, done)
    show_settings(uid, chat_id)


def handle_draft_action(cb: dict, uid: int, chat_id: int, msg_id: int | None, user_row: dict, parts: list) -> None:
    lang = safe_lang(user_row.get("lang"))
    cb_id = cb.get("id")
    if len(parts) < 4:
        tg.answer_cb(cb_id, t(lang, "misc.invalid_data"), alert=True)
        return
    action, kind = parts[0], parts[1]
    cid = int(parts[2]) if parts[2].isdigit() else None
    day_date = parse_date(parts[3])
    campaign = engine.get_campaign(cid) if cid else None
    if not campaign or not day_date or kind not in ("badges", "final"):
        tg.answer_cb(cb_id, t(lang, "misc.unknown_action"), alert=True)
        return
    if action == "approve_draft":
        tg.answer_cb(cb_id, t(lang, "badge.approved"))
        tg.send_msg(chat_id, t(lang, "badge.approved"))
        return
    if action == "copy_draft":
        text = engine.get_draft(campaign, day_date, kind)
        tg.answer_cb(cb_id)
        tg.send_msg(chat_id, t(lang, "badge.copy_prompt") + "\n\n" + text)
        return
    # raw_draft
    tg.answer_cb(cb_id)
    if kind == "badges":
        badges = engine.get_badges(cid, day_date)
        start = parse_date(campaign.get("start_date"))
        day_num = ((day_date - start).days + 1) if start else 1
        text = build_badge_raw_check(day_num, day_date, badges, lang)
    else:
        text = engine.get_draft(campaign, day_date, kind)
        badges = engine.get_badges(cid)
        raw_lines = [t(lang, "badge.final_badges")]
        for b in badges:
            raw_lines.append(
                t(
                    lang,
                    "badge.raw_line",
                    id=b.get("id", "-"),
                    name=b.get("display_name") or "—",
                    badge=badge_name(lang, b.get("badge_key", "")),
                    reason=t(lang, f"badge.reason.{b.get('reason') or b.get('badge_key')}"),
                )
            )
        text = text + "\n\n" + "\n".join(raw_lines)
    _finish_result(chat_id, msg_id, text, [[tg.btn(t(lang, "common.menu"), "menu")]])


def handle_update(update: dict) -> None:
    started = time.monotonic()
    kind = "unknown"
    try:
        if "callback_query" in update:
            kind = "callback"
            cb = update["callback_query"]
            log_event("callback_received", callback_id=cb.get("id"), user_id=(cb.get("from") or {}).get("id"))
            handle_callback(cb)
        elif "message" in update:
            msg = update["message"]
            kind = "message"
            chat_type = (msg.get("chat") or {}).get("type")
            if chat_type in ("group", "supergroup"):
                handle_group_message(msg)
            else:
                handle_private_message(msg)
    except Exception as exc:
        log_event("update_error", update_id=update.get("update_id"), error=str(exc))
        try:
            chat = ((update.get("message") or {}).get("chat") or {}).get("id")
            if chat and update.get("message"):
                tg.send_msg(chat, "⚠️ Little Mary gặp lỗi xử lý. Kiểm tra log Vercel (update_error) hoặc chạy sql/little_mary.sql nếu thiếu bảng.")
        except Exception:
            pass
    finally:
        log_event(
            "update_done",
            update_id=update.get("update_id"),
            callback_id=(update.get("callback_query") or {}).get("id") if kind == "callback" else None,
            kind=kind,
            latency_ms=int((time.monotonic() - started) * 1000),
        )
