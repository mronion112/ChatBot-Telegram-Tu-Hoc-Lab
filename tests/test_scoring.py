import unittest
from datetime import date, timedelta

from mary import content, lm2scoring


class TestScoring(unittest.TestCase):
    def test_parse_hhmm(self):
        self.assertEqual(lm2scoring.parse_hhmm("10:00"), 600)
        self.assertEqual(lm2scoring.parse_hhmm("00:00"), 0)
        self.assertEqual(lm2scoring.parse_hhmm("23:59"), 1439)
        self.assertIsNone(lm2scoring.parse_hhmm("24:00"))
        self.assertIsNone(lm2scoring.parse_hhmm("9:30"))
        self.assertIsNone(lm2scoring.parse_hhmm("abc"))

    def test_day_no(self):
        start = date(2026, 12, 1)
        self.assertEqual(lm2scoring.day_no_for(start, date(2026, 12, 1)), 1)
        self.assertEqual(lm2scoring.day_no_for(start, date(2026, 12, 7)), 7)
        self.assertEqual(lm2scoring.day_no_for(start, date(2026, 12, 8)), 8)

    def test_streak_consecutive_gap_return(self):
        d1 = date(2026, 12, 1)
        cur, longest = lm2scoring.compute_streak(0, 0, None, d1)
        self.assertEqual((cur, longest), (1, 1))
        cur, longest = lm2scoring.compute_streak(cur, longest, d1, d1 + timedelta(days=1))
        self.assertEqual((cur, longest), (2, 2))
        # bo ngay -> dut chuoi
        cur, longest = lm2scoring.compute_streak(cur, longest, d1 + timedelta(days=1), d1 + timedelta(days=3))
        self.assertEqual((cur, longest), (1, 2))
        # cung ngay khong tang
        cur, longest = lm2scoring.compute_streak(cur, longest, d1 + timedelta(days=3), d1 + timedelta(days=3))
        self.assertEqual((cur, longest), (1, 2))

    def test_competition_ranks(self):
        ranks = lm2scoring.competition_ranks({1: 10, 2: 8, 3: 8, 4: 6})
        self.assertEqual(ranks, {1: 1, 2: 2, 3: 2, 4: 4})

    def test_next_milestone(self):
        milestones = content.badge_milestones()
        self.assertEqual(lm2scoring.next_milestone(0, milestones)["days"], 3)
        self.assertEqual(lm2scoring.next_milestone(2, milestones)["days"], 3)
        self.assertEqual(lm2scoring.next_milestone(3, milestones)["days"], 7)
        self.assertIsNone(lm2scoring.next_milestone(100, milestones))

    def test_class_name_validation(self):
        ok, err, name, sheet = lm2scoring.validate_class_name("  Class   2026-4 ")
        self.assertTrue(ok)
        self.assertEqual(name, "Class 2026-4")
        self.assertEqual(sheet, "Class 2026-4")
        for bad in ["", "   ", "Lớp [A]", "Lớp:A", "Lớp*", "Lớp/1", "Lớp\\1", "'Class'", "a" * 81]:
            ok, err, _, _ = lm2scoring.validate_class_name(bad)
            self.assertFalse(ok, bad)
        self.assertLessEqual(len(lm2scoring.validate_class_name("x" * 80)[3]), 100)

    def test_record_keys_and_format(self):
        self.assertEqual(lm2scoring.sheet_record_key(7, 9001, date(2026, 12, 24)), "7:9001:2026-12-24")
        self.assertEqual(lm2scoring.register_record_key(12), "register:12")
        self.assertEqual(lm2scoring.ddmmyyyy(date(2026, 1, 5)), "05/01/2026")
        self.assertEqual(lm2scoring.status_label("COMPLETED"), "Hoàn thành")
        self.assertEqual(lm2scoring.status_label("REST_DAY"), "Nghỉ có xác nhận")
        self.assertEqual(lm2scoring.status_label("UNCONFIRMED"), "Chưa phản hồi")
        self.assertNotEqual(lm2scoring.status_label("REST_DAY"), lm2scoring.status_label("UNCONFIRMED"))
        self.assertEqual(lm2scoring.completion_rate(3, 10), 30.0)
        self.assertEqual(lm2scoring.completion_rate(0, 0), 0.0)

    def test_callback_data_lengths(self):
        longest_id = max((t["id"] for t in content.curriculum()["tasks"]), key=len)
        samples = [
            f"t|2026-12-24|{longest_id}", f"d|2026-12-24|{longest_id}", "c|2026-12-24",
            "tc|mv4|123|9900000201|123", "tc|stu|123|9900000201", "tc|repd|123|2026-12-24",
        ]
        for data in samples:
            self.assertLessEqual(len(data.encode("utf-8")), 64, data)


if __name__ == "__main__":
    unittest.main()
