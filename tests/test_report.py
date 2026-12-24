import unittest
from datetime import date, datetime

from mary import content, lm2report
from mary.core import VN_TZ


class TestSheetRows(unittest.TestCase):
    def setUp(self):
        self.knot = "SPEAKING_CONFIDENCE"
        self.snap = content.task_snapshot(3, self.knot)
        self.assignment = {
            "id": 5, "cycle_id": 2, "user_id": 10, "class_id": 1,
            "local_date": "2026-12-24", "day_no": 3, "knot": self.knot,
            "tasks_snapshot": self.snap,
        }
        self.student = {
            "user_id": 10, "display_name": "An", "username": "anng",
            "cefr_level": "A2", "knot": self.knot, "reminder_time": "10:00",
        }
        self.status = {
            "status": "COMPLETED", "completed_count": 2,
            "confirmed_at": "2026-12-24T10:35:00+07:00", "points_awarded": 5,
        }
        self.streak = {"current_streak": 4, "longest_streak": 6}
        self.completed = set(self.snap["task_ids"][:2])
        self.now = datetime(2026, 12, 24, 12, 0, tzinfo=VN_TZ)

    def test_daily_row_completed(self):
        row = lm2report.daily_sheet_row(
            self.assignment, self.status, self.completed, self.student, self.streak,
            [{"word_text": "apple"}, {"word_text": "book"}],
            [{"text": "hôm nay vui"}], self.now,
        )
        self.assertEqual(len(row), 21)
        self.assertEqual(row[0], "24/12/2026")
        self.assertEqual(row[1], "An")
        self.assertEqual(row[2], "10")
        self.assertEqual(row[4], "A2")
        self.assertEqual(row[6], "3")
        self.assertEqual(row[7], "Chưa dám nói")
        self.assertTrue(row[8].startswith("☑"))
        self.assertTrue(row[9].startswith("☑"))
        self.assertTrue(row[10].startswith("□"))
        self.assertEqual(row[11], "2")
        self.assertEqual(row[12], "Hoàn thành")
        self.assertEqual(row[14], "5")
        self.assertEqual(row[15], "4")
        self.assertEqual(row[16], "6")
        self.assertEqual(row[17], "apple, book")
        self.assertEqual(row[18], "hôm nay vui")
        self.assertEqual(row[20], "1:10:2026-12-24")

    def test_statuses_distinct(self):
        rest = lm2report.daily_sheet_row(
            self.assignment, {"status": "REST_DAY", "completed_count": 0, "points_awarded": 0},
            set(), self.student, self.streak, [], [], self.now,
        )
        unconf = lm2report.daily_sheet_row(
            self.assignment, {"status": "UNCONFIRMED", "completed_count": 0, "points_awarded": 0},
            set(), self.student, self.streak, [], [], self.now,
        )
        self.assertEqual(rest[12], "Nghỉ có xác nhận")
        self.assertEqual(rest[15], "4")
        self.assertEqual(unconf[12], "Chưa phản hồi")
        self.assertEqual(unconf[11], "0")
        self.assertEqual(unconf[14], "0")

    def test_register_log_row(self):
        event = {"id": 7, "event": "REGISTERED", "created_at": "2026-12-24T08:00:00+07:00"}
        row = lm2report.register_log_row(event, self.student, "", "Class 2026-1", "student")
        self.assertEqual(len(row), 12)
        self.assertEqual(row[1], "REGISTERED")
        self.assertEqual(row[2], "An")
        self.assertEqual(row[3], "10")
        self.assertEqual(row[4], "@anng")
        self.assertEqual(row[6], "Class 2026-1")
        self.assertEqual(row[11], "register:7")


class TestReports(unittest.TestCase):
    def test_teacher_report_text(self):
        data = {
            "active_count": 4, "completed": 2, "rest": 1, "unconfirmed": 1, "rate": 50.0,
            "students": [
                {"name": "An", "status": "COMPLETED", "completed_count": 2,
                 "current_streak": 4, "longest_streak": 6, "badges": ["Người khởi đầu"],
                 "notes": ["hôm nay vui"]},
                {"name": "Bảo", "status": "REST_DAY", "completed_count": 0,
                 "current_streak": 0, "longest_streak": 2, "badges": [], "notes": []},
                {"name": "Chi", "status": "UNCONFIRMED", "completed_count": 0,
                 "current_streak": 1, "longest_streak": 1, "badges": [], "notes": []},
                {"name": "Dũng", "status": "COMPLETED", "completed_count": 1,
                 "current_streak": 3, "longest_streak": 3, "badges": [], "notes": []},
            ],
            "notable_streak": ["An — Streak 4 ngày — 🏅 Người khởi đầu"],
            "sheet_sync_status": "đã đồng bộ",
        }
        text = lm2report.teacher_report_text("Class 2026-1", date(2026, 12, 24), data, "21:00")
        for needle in ["Class 2026-1", "24/12/2026", "Học viên đang active: 4",
                       "Hoàn thành ít nhất 1 việc: 2", "Nghỉ có xác nhận: 1",
                       "Chưa phản hồi: 1", "Tỷ lệ hoàn thành: 50.0%", "An — 2/3 việc",
                       "hôm nay vui", "Streak nổi bật", "Google Sheets: đã đồng bộ"]:
            self.assertIn(needle, text)
        self.assertNotIn("10", text.split("Danh sách học viên")[0])

    def test_day7_summary_text(self):
        student = {"display_name": "An"}
        cycle = {"knot": "SPEAKING_CONFIDENCE", "start_date": "2026-12-18"}
        statuses = [
            {"status": "COMPLETED", "completed_count": 2},
            {"status": "COMPLETED", "completed_count": 1},
            {"status": "REST_DAY", "completed_count": 0},
            {"status": "UNCONFIRMED", "completed_count": 0},
            {"status": "COMPLETED", "completed_count": 3},
            {"status": "COMPLETED", "completed_count": 1},
            {"status": "COMPLETED", "completed_count": 2},
        ]
        text = lm2report.day7_summary_text(
            student, cycle, statuses, 25, {"current_streak": 5, "longest_streak": 7},
            [{"badge_name": "Người giữ lửa"}],
        )
        self.assertIn("Số ngày hoạt động: 5/7", text)
        self.assertIn("Số việc đã hoàn thành: 9", text)
        self.assertIn("Tổng điểm: 25", text)
        self.assertIn("Người giữ lửa", text)
        self.assertIn("Bạn muốn tiếp tục", text)
        text2 = lm2report.day7_summary_text(
            student, cycle, statuses, 25, {"current_streak": 5, "longest_streak": 7}, [],
            with_choice=False, next_knot="NO_USAGE_CONTEXT", next_start=date(2026, 12, 25),
        )
        self.assertIn("Nút thắt đã chọn cho chu kỳ tiếp theo", text2)
        self.assertIn("25/12/2026", text2)
        self.assertNotIn("Bạn muốn tiếp tục", text2)

    def test_dashboard_and_leaderboard(self):
        rows = lm2report.dashboard_values(
            datetime(2026, 12, 24, 22, 0, tzinfo=VN_TZ),
            {"classes": 3, "students": 30, "active_today": 12, "rest_today": 3,
             "unconfirmed_today": 15, "rate_today": 40.0},
            [["Class 2026-1", "10", "5", "1", "4", "50.0%"]],
            [["An", "Class 2026-1", "35", "7", "7", "Người giữ lửa"]],
        )
        flat = "\n".join(" | ".join(str(c) for c in row) for row in rows)
        self.assertIn("Tự Học Lab — Dashboard", flat)
        self.assertIn("Tổng lớp active | 3", flat)
        self.assertIn("Tỷ lệ hoàn thành hôm nay | 40.0%", flat)
        self.assertIn("Class 2026-1 | 10 | 5 | 1 | 4 | 50.0%", flat)
        students = [
            {"user_id": 1, "display_name": "A"}, {"user_id": 2, "display_name": "B"},
            {"user_id": 3, "display_name": "C"}, {"user_id": 4, "display_name": "D"},
        ]
        board = lm2report.class_leaderboard(
            students, {1: 10, 2: 8, 3: 8, 4: 6},
            {1: {"current_streak": 2, "longest_streak": 3}}, {},
        )
        by_id = {r["user_id"]: r for r in board}
        self.assertEqual([by_id[i]["rank"] for i in (1, 2, 3, 4)], [1, 2, 2, 4])


if __name__ == "__main__":
    unittest.main()
