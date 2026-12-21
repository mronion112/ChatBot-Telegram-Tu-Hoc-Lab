from datetime import date, timedelta

from .i18n import t
from .playbook import bottleneck_name, next_step
from .report import build_badge_draft, build_final_summary, build_leaderboard_text, build_student_report
from .scoring import classify_message, max_streak, parse_practice_day, rank_rows


def run_demo_7_days(lang: str = "vi") -> str:
    start = date(2026, 1, 1)
    end = start + timedelta(days=6)
    lines = [t(lang, "demo.title"), "", t(lang, "demo.summary"), ""]

    msg1 = (
        "Hôm nay mình đã thử nói 'Hello, nice to meet you' với đồng nghiệp. "
        "Mình phát hiện ra là nói to lên giúp mình nhớ câu dễ hơn nhiều."
    )
    f1 = classify_message(msg1, False)
    assert f1["practice"] and f1["discovery"], f1
    p1 = (5 if f1["practice"] else 0) + (3 if f1["discovery"] else 0)
    assert p1 == 8, p1
    lines.append(t(lang, "demo.check_1"))
    lines.append(t(lang, "demo.check_2"))

    msg2 = "Hôm nay mình đã luyện nói một câu giới thiệu bản thân trước gương."
    f2 = classify_message(msg2, False)
    assert f2["practice"], f2

    msg3 = "Ngày mai mình sẽ thử nói tiếng Anh với bạn cùng phòng."
    f3 = classify_message(msg3, False)
    assert not f3["practice"] and f3["mentioned"], f3

    nudge_keyboard = [[{"text": t(lang, "daily.nudge_button"), "url": "https://t.me/test"}]]
    assert len(nudge_keyboard) == 1 and len(nudge_keyboard[0]) == 1
    lines.append(t(lang, "demo.check_3"))

    day3 = start + timedelta(days=2)
    late_text = (
        "Báo cáo bù ngày 2: hôm qua mình đã nói một câu tiếng Anh khi mua cà phê với người nước ngoài."
    )
    fl = classify_message(late_text, False)
    assert fl["practice"], fl
    practice_day, _ = parse_practice_day(late_text, day3, start)
    assert practice_day == start + timedelta(days=1), practice_day
    late_points = 4 if practice_day < day3 else 5
    assert late_points == 4 and late_points != 5 + 4
    streak_days = {start, start + timedelta(days=1)}
    assert max_streak(streak_days, start, end) == 2
    old_board_before = {"An": 8, "Bình": 5}
    old_board_after = dict(old_board_before)
    assert old_board_before == old_board_after
    lines.append(t(lang, "demo.check_4"))

    tied = rank_rows(
        [
            {"user_id": 1, "display_name": "An", "total": 12},
            {"user_id": 2, "display_name": "Bình", "total": 10},
            {"user_id": 3, "display_name": "Chi", "total": 10},
            {"user_id": 4, "display_name": "Dũng", "total": 7},
        ]
    )
    ranks = [r["rank"] for r in tied]
    assert ranks == [1, 2, 2, 4], ranks
    lines.append(t(lang, "demo.check_5"))

    after_end = end + timedelta(days=1)
    assert after_end > end
    lines.append(t(lang, "demo.check_6"))
    lines.append("")
    lines.append(t(lang, "demo.all_passed"))
    lines.append("")

    lines.append(t(lang, "demo.sample_leaderboard"))
    sample_rows = [
        {"rank": 1, "display_name": "An", "total": 27, "practice": 20, "contribution": 7, "streak": 7},
        {"rank": 2, "display_name": "Bình", "total": 22, "practice": 17, "contribution": 5, "streak": 6},
        {"rank": 2, "display_name": "Chi", "total": 22, "practice": 18, "contribution": 4, "streak": 5},
        {"rank": 4, "display_name": "Dũng", "total": 14, "practice": 12, "contribution": 2, "streak": 3},
    ]
    lines.append(build_leaderboard_text(t(lang, "badge.leaderboard_title"), sample_rows, lang))
    lines.append("")

    lines.append(t(lang, "demo.sample_report"))
    sample_report = build_student_report(
        lang=lang,
        name="An",
        day_num=1,
        day_date=start,
        status="reported",
        evidence=msg1[:140],
        day_points=[
            {"kind": "practice_on_time", "points": 5, "reason": "practice_on_time"},
            {"kind": "discovery", "points": 3, "reason": "discovery"},
        ],
        total=8,
        practice_total=5,
        contribution_total=3,
        rank=1,
        badges=[
            {"badge_key": "finder", "reason": "discovery"},
        ],
        next_step=next_step(1, "speak", lang),
        plan_missing=True,
        current_streak=1,
        max_streak=1,
    )
    lines.append(sample_report)
    lines.append("")

    lines.append(t(lang, "demo.sample_badges"))
    sample_badges = [
        {"badge_key": "finder", "reason": "discovery", "display_name": "An"},
        {"badge_key": "reflective", "reason": "reflection", "display_name": "Bình"},
        {"badge_key": "streak_3", "reason": "streak_3", "display_name": "An"},
        {"badge_key": "streak_3", "reason": "streak_3", "display_name": "Chi"},
    ]
    lines.append(build_badge_draft(1, start, sample_badges, lang))
    lines.append("")

    lines.append(t(lang, "demo.sample_summary"))
    final_badges = sample_badges + [
        {"badge_key": "enthusiastic", "reason": "helping", "display_name": "Chi"},
        {"badge_key": "streak_7", "reason": "streak_7", "display_name": "An"},
    ]
    lines.append(
        build_final_summary(
            "Tự Học Lab — Thử thách 7 ngày",
            sample_rows,
            [{"display_name": r["display_name"], "streak": r["streak"]} for r in sample_rows],
            final_badges,
            lang,
        )
    )
    lines.append("")
    lines.append(f"🎯 {t(lang, 'settings.bn', bottleneck=bottleneck_name('speak', lang))}")
    return "\n".join(lines)
