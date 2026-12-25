import re
import unittest
from datetime import timedelta

from mary import content, lm2bot, lm2scoring
from mary.core import vn_today


class TestBotKeyboards(unittest.TestCase):
    def setUp(self):
        self.knot = "USING_EXPRESSIONS"
        self.snap = content.task_snapshot(4, self.knot)
        self.date_str = "2026-12-24"
        self.assignment = {
            "id": 1, "cycle_id": 1, "user_id": 1, "class_id": 1,
            "local_date": self.date_str, "day_no": 4, "knot": self.knot,
            "tasks_snapshot": self.snap,
        }

    def _all_callbacks(self, kb):
        return [b["callback_data"] for row in kb for b in row]

    def test_daily_message(self):
        text, kb = lm2bot._daily_message(self.assignment, "vi")
        self.assertIn(content.day_info(4)["intro"], text)
        for task in self.snap["tasks"]:
            self.assertIn(task["title"], text)
        cbs = self._all_callbacks(kb)
        self.assertEqual(sum(1 for c in cbs if c.startswith("d|")), 3)
        self.assertIn(f"tick|{self.date_str}", cbs)
        self.assertIn("home_s", cbs)
        for c in cbs:
            self.assertLessEqual(len(c.encode("utf-8")), 64, c)

    def test_tick_keyboard(self):
        first_id = self.snap["task_ids"][0]
        kb = lm2bot._tick_keyboard(self.assignment, {first_id}, "vi")
        cbs = self._all_callbacks(kb)
        for tid in self.snap["task_ids"]:
            self.assertIn(f"t|{self.date_str}|{tid}", cbs)
        self.assertIn(f"c|{self.date_str}", cbs)
        self.assertIn(f"r|{self.date_str}", cbs)
        self.assertIn("home_s", cbs)
        labels = [b["text"] for row in kb for b in row]
        self.assertTrue(any(label.startswith("☑️") for label in labels))
        self.assertTrue(any(label.startswith("⬜") for label in labels))
        self.assertTrue(any("(1)" in label for label in labels))
        for c in cbs:
            self.assertLessEqual(len(c.encode("utf-8")), 64, c)

    def test_awaiting_kb(self):
        kb = lm2bot._awaiting_kb("vi")
        cbs = self._all_callbacks(kb)
        for k in content.knot_keys():
            self.assertIn(f"nk|{k}", cbs)
        self.assertIn("home_s", cbs)

    def test_dashboards(self):
        for kb in (lm2bot._student_kb("vi"), lm2bot._student_kb("vi", True), lm2bot._teacher_kb("vi")):
            cbs = self._all_callbacks(kb)
            for c in cbs:
                self.assertLessEqual(len(c.encode("utf-8")), 64, c)
        student_cbs = self._all_callbacks(lm2bot._student_kb("vi"))
        for expected in ("today", "tick_open", "progress", "streak", "vocab", "notes",
                         "reminder", "knot", "help"):
            self.assertIn(expected, student_cbs)
        self.assertNotIn("teacher_open", student_cbs)
        self.assertIn("teacher_open", self._all_callbacks(lm2bot._student_kb("vi", True)))
        teacher_cbs = self._all_callbacks(lm2bot._teacher_kb("vi"))
        for expected in ("tc|classes", "tc|report_today", "tc|report_date", "tc|students",
                         "tc|streak", "tc|settings", "tc|help", "student_open"):
            self.assertIn(expected, teacher_cbs)
        for removed in ("tc|move", "tc|create"):
            self.assertNotIn(removed, teacher_cbs)
        self.assertEqual([b["callback_data"] for row in lm2bot._home_kb("vi") for b in row], ["home_s"])
        self.assertEqual([b["callback_data"] for row in lm2bot._teacher_home_kb("vi") for b in row], ["home_t"])

    def test_next_cycle_start(self):
        today = vn_today()
        open_cycle = {"start_date": (today - timedelta(days=7)).isoformat()}
        self.assertEqual(lm2bot._next_cycle_start(open_cycle), today)
        open_cycle2 = {"start_date": (today - timedelta(days=10)).isoformat()}
        self.assertEqual(lm2bot._next_cycle_start(open_cycle2), today)
        open_cycle3 = {"start_date": (today - timedelta(days=6)).isoformat()}
        self.assertEqual(lm2bot._next_cycle_start(open_cycle3), today + timedelta(days=1))

    def test_parse_date(self):
        self.assertEqual(lm2bot._parse_date_input("2026-12-24").isoformat(), "2026-12-24")
        self.assertEqual(lm2bot._parse_date_input("24/12/2026").isoformat(), "2026-12-24")
        self.assertIsNone(lm2bot._parse_date_input("12/31/2026"))
        self.assertIsNone(lm2bot._parse_date_input("abc"))

    def test_i18n_templates_format(self):
        from mary import i18n
        from mary.i18n import t

        data = i18n._load("vi")
        for key, value in data.items():
            if not key.startswith("lm2."):
                continue
            fields = re.findall(r"\{([a-zA-Z0-9_]+)\}", value)
            kwargs = {f: "x" for f in fields}
            rendered = t("vi", key, **kwargs)
            self.assertNotEqual(rendered, key)
            self.assertNotIn("{", rendered)


if __name__ == "__main__":
    unittest.main()
