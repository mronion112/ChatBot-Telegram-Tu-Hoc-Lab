from .i18n import t
from .scoring import BADGE_ORDER
from .tg import btn


def badge_name(lang: str, key: str) -> str:
    return t(lang, f"badge.key.{key}")


def badge_reason(lang: str, token: str) -> str:
    return t(lang, f"badge.reason.{token}")


def _group_badges(badges: list[dict]) -> list[tuple[str, list[str]]]:
    grouped: dict[str, list[str]] = {}
    for row in badges:
        key = row.get("badge_key")
        if not key:
            continue
        name = row.get("display_name") or row.get("name") or "—"
        grouped.setdefault(key, [])
        if name not in grouped[key]:
            grouped[key].append(name)
    ordered_keys = [k for k in BADGE_ORDER if k in grouped] + [k for k in grouped if k not in BADGE_ORDER]
    return [(k, grouped[k]) for k in ordered_keys]


def format_badge_lists(lang: str, badges: list[dict]) -> str:
    groups = _group_badges(badges)
    if not groups:
        return t(lang, "badge.none")
    blocks = []
    for key, names in groups:
        blocks.append(f"🏅 {badge_name(lang, key)}\n" + "\n".join(f"• {n}" for n in names))
    return "\n\n".join(blocks)


def build_badge_draft(day_num: int, day_date, badges: list[dict], lang: str = "vi") -> str:
    title = t(lang, "badge.report_title", day=day_num, date=day_date.isoformat())
    body = format_badge_lists(lang, badges)
    return f"{title}\n\n{body}"


def build_badge_raw_check(day_num: int, day_date, badges: list[dict], lang: str = "vi") -> str:
    title = t(lang, "badge.raw_title", title=t(lang, "badge.report_title", day=day_num, date=day_date.isoformat()))
    if not badges:
        return f"{title}\n\n{t(lang, 'badge.none')}"
    lines = [title, ""]
    for row in sorted(badges, key=lambda r: (BADGE_ORDER.index(r["badge_key"]) if r.get("badge_key") in BADGE_ORDER else 99, r.get("id", 0))):
        lines.append(
            t(
                lang,
                "badge.raw_line",
                id=row.get("id", "-"),
                name=row.get("display_name") or "—",
                badge=badge_name(lang, row.get("badge_key", "")),
                reason=badge_reason(lang, row.get("reason") or row.get("badge_key", "")),
            )
        )
    return "\n".join(lines)


def build_leaderboard_text(title: str, rows: list[dict], lang: str) -> str:
    lines = [title, ""]
    if not rows:
        lines.append(t(lang, "badge.leaderboard_empty"))
        return "\n".join(lines)
    for row in rows:
        lines.append(
            t(
                lang,
                "badge.leaderboard_line",
                rank=row.get("rank", "-"),
                name=row.get("display_name") or "—",
                total=row.get("total", 0),
                practice=row.get("practice", 0),
                contribution=row.get("contribution", 0),
                streak=row.get("streak", 0),
            )
        )
    return "\n".join(lines)


def build_final_summary(
    campaign_title: str,
    leaders: list[dict],
    streaks: list[dict],
    badges: list[dict],
    lang: str = "vi",
) -> str:
    lines = [t(lang, "badge.final_title")]
    if campaign_title:
        lines.append(f"📁 {campaign_title}")
    lines.append("")
    lines.append(t(lang, "badge.final_board"))
    if leaders:
        for row in leaders:
            lines.append(
                t(
                    lang,
                    "badge.leaderboard_line",
                    rank=row.get("rank", "-"),
                    name=row.get("display_name") or "—",
                    total=row.get("total", 0),
                    practice=row.get("practice", 0),
                    contribution=row.get("contribution", 0),
                    streak=row.get("streak", 0),
                )
            )
    else:
        lines.append(t(lang, "badge.leaderboard_empty"))
    lines.append("")
    lines.append(t(lang, "badge.final_streaks"))
    active_streaks = [s for s in streaks if int(s.get("streak", 0)) > 0]
    if active_streaks:
        for s in sorted(active_streaks, key=lambda x: (-int(x.get("streak", 0)), str(x.get("display_name")))):
            lines.append(t(lang, "badge.final_streak_line", name=s.get("display_name") or "—", streak=s.get("streak", 0)))
    else:
        lines.append("—")
    lines.append("")
    lines.append(t(lang, "badge.final_badges"))
    lines.append(format_badge_lists(lang, badges) if badges else t(lang, "badge.no_badges_list"))
    lines.append("")
    lines.append(t(lang, "badge.final_note"))
    return "\n".join(lines)


def build_student_report(
    lang: str,
    name: str,
    day_num: int,
    day_date,
    status: str,
    evidence: str,
    day_points: list[dict],
    total: int,
    practice_total: int,
    contribution_total: int,
    rank: int | None,
    badges: list[dict],
    next_step: str,
    plan_missing: bool,
    current_streak: int,
    max_streak: int,
) -> str:
    lines: list[str] = []
    if status == "none":
        lines.append(t(lang, "daily.no_report_opening", name=name))
        lines.append("")
        lines.append(t(lang, "report.title", day=day_num, date=day_date.isoformat()))
    else:
        lines.append(t(lang, "report.title", day=day_num, date=day_date.isoformat()))
        if status == "mentioned":
            lines.append(t(lang, "daily.mentioned_opening", name=name))
    lines.append(t(lang, "report.status", status=t(lang, f"status.{status}")))
    if evidence:
        lines.append(t(lang, "report.evidence", text=evidence))
    if plan_missing:
        lines.append(t(lang, "report.plan_missing", reminder=t(lang, "stu.plan_missing_reminder")))
    lines.append("")
    lines.append(t(lang, "report.points_today"))
    if day_points:
        for p in day_points:
            kind = p.get("kind", "")
            reason_key = p.get("reason") or kind
            lines.append(
                f"• {t(lang, 'point.' + kind)} — {t(lang, 'point.reason.' + reason_key)}"
            )
    else:
        lines.append(f"• {t(lang, 'report.no_points_today')}")
    lines.append("")
    lines.append(
        t(
            lang,
            "report.total",
            total=total,
            practice=practice_total,
            contribution=contribution_total,
        )
    )
    if rank:
        lines.append(t(lang, "report.rank", rank=rank))
    else:
        lines.append(t(lang, "report.rank_none"))
    lines.append(t(lang, "report.streak", current=current_streak, max=max_streak))
    if badges:
        lines.append(t(lang, "report.badges"))
        for b in badges:
            lines.append(
                t(
                    lang,
                    "report.badge_line",
                    name=badge_name(lang, b.get("badge_key", "")),
                    reason=badge_reason(lang, b.get("reason") or b.get("badge_key", "")),
                )
            )
    if next_step:
        lines.append("")
        lines.append(t(lang, "report.next", text=next_step))
    return "\n".join(lines)


def draft_keyboard(lang: str, campaign_id: int, kind: str, day_date, date_str: str) -> list:
    return [
        [btn(t(lang, "badge.copy_btn"), f"copy_draft:{kind}:{campaign_id}:{date_str}")],
        [
            btn(t(lang, "badge.raw_btn"), f"raw_draft:{kind}:{campaign_id}:{date_str}"),
            btn(t(lang, "badge.approve_btn"), f"approve_draft:{kind}:{campaign_id}:{date_str}"),
        ],
    ]
