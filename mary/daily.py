from datetime import date, time as dtime, timedelta

from . import db, engine, tg
from .core import day_close_dt, log_event, parse_date, vn_dt
from .i18n import safe_lang, t
from .playbook import bottleneck_name, suggestion


def _send_daily_suggestion(campaign: dict, user: dict, day: int, today: date) -> None:
    uid = int(user["user_id"])
    lang = safe_lang(user.get("lang"))
    bottleneck = user.get("bottleneck") or "speak"
    cid = int(campaign["id"])
    date_str = today.isoformat()
    text = t(
        lang,
        "daily.suggestion",
        day=day,
        date=date_str,
        bottleneck=bottleneck_name(bottleneck, lang),
        suggestion=suggestion(day, bottleneck, lang),
    )
    keyboard = [
        [tg.btn(t(lang, "stu.plan_playbook"), f"plan:playbook:{cid}:{date_str}")],
        [tg.btn(t(lang, "stu.plan_adjust"), f"plan:adjust:{cid}:{date_str}")],
    ]
    res = tg.send_msg(uid, text, keyboard)
    if not res:
        log_event("daily_suggestion_send_failed", user_id=uid, campaign_id=cid)


def _send_nudge(campaign: dict, user: dict, group_url: str | None) -> None:
    uid = int(user["user_id"])
    lang = safe_lang(user.get("lang"))
    name = (user.get("preferred_name") or user.get("display_name") or "bạn").strip()
    text = t(lang, "daily.nudge", name=name)
    button_text = t(lang, "daily.nudge_button")
    if group_url:
        keyboard = [[tg.url_btn(button_text, group_url)]]
    else:
        keyboard = [[tg.btn(button_text, "open_group_hint")]]
    res = tg.send_msg(uid, text, keyboard)
    if not res:
        log_event("daily_nudge_send_failed", user_id=uid, campaign_id=int(campaign["id"]))


def tick_campaign(campaign: dict, now=None) -> dict:
    now = now or vn_dt()
    cid = int(campaign["id"])
    start = parse_date(campaign.get("start_date"))
    end = engine.campaign_end_date(campaign)
    result = {
        "campaign_id": cid,
        "closed": [],
        "suggestions": 0,
        "nudges": 0,
    }
    if not start or not end:
        return result

    for n in range(1, 8):
        day_date = start + timedelta(days=n - 1)
        if now >= day_close_dt(day_date) and not engine.is_day_closed(cid, day_date):
            closed = engine.close_day(campaign, day_date)
            result["closed"].append(closed)
            campaign = engine.get_campaign(cid) or campaign
            if campaign.get("closed"):
                return result

    campaign = engine.get_campaign(cid) or campaign
    if campaign.get("closed"):
        return result

    today = now.date()
    if engine.is_day_closed(cid, today):
        return result
    day = engine.campaign_day(campaign, today)
    if day < 1 or day > 7:
        return result

    members = [u for u in engine.get_member_users(cid) if u.get("dm_started")]
    if not members:
        return result

    if now.time() >= dtime(23, 45):
        group_url = engine.resolve_group_url(campaign)
        for user in members:
            uid = int(user["user_id"])
            practice = db.sb_select_one(
                "mary_points",
                {
                    "campaign_id": f"eq.{cid}",
                    "user_id": f"eq.{uid}",
                    "day_date": f"eq.{today.isoformat()}",
                    "kind": "in.(practice_on_time,practice_late)",
                    "select": "id",
                },
            )
            if practice:
                continue
            job_key = f"nudge:{cid}:{today.isoformat()}:{uid}"
            if not db.claim_job(job_key):
                continue
            _send_nudge(campaign, user, group_url)
            result["nudges"] += 1
        return result

    for user in members:
        hour = user.get("reminder_hour")
        if hour is None:
            continue
        try:
            hour = int(hour)
        except Exception:
            continue
        if now.hour < hour:
            continue
        uid = int(user["user_id"])
        job_key = f"remind:{cid}:{today.isoformat()}:{uid}"
        if not db.claim_job(job_key):
            continue
        _send_daily_suggestion(campaign, user, day, today)
        result["suggestions"] += 1
    return result


def run_cron() -> dict:
    now = vn_dt()
    campaigns = db.sb_select_all(
        "mary_campaigns",
        {"status": "eq.live", "closed": "eq.false", "select": "*"},
    )
    summary = {"now": now.isoformat(), "campaigns": []}
    for campaign in campaigns:
        try:
            summary["campaigns"].append(tick_campaign(campaign, now))
        except Exception as exc:
            log_event("cron_campaign_error", campaign_id=campaign.get("id"), error=str(exc))
            summary["campaigns"].append({
                "campaign_id": campaign.get("id"),
                "error": str(exc),
            })
    log_event("cron_tick", now=summary["now"], campaigns=len(summary["campaigns"]))
    return summary
