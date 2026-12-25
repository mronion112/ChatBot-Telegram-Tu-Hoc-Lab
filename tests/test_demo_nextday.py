import unittest
from datetime import timedelta
from unittest.mock import patch

from mary import lm2bot
from mary.core import vn_today


class TestDemoNextday(unittest.TestCase):
    def test_today_for_offset(self):
        with patch.object(lm2bot.lm2db, "demo_offset", return_value=3):
            self.assertEqual(lm2bot._today_for({"user_id": 1}), vn_today() + timedelta(days=3))

    def test_nextday_non_demo(self):
        sent = []
        with patch.object(lm2bot.lm2db, "is_teacher", return_value=False), \
             patch.object(lm2bot.lm2db, "get_student",
                          return_value={"user_id": 100, "onboarding_done": True, "lang": "vi"}), \
             patch.object(lm2bot.lm2db, "demo_mode_enabled", return_value=True), \
             patch.object(lm2bot.lm2db, "is_demo_student", return_value=False), \
             patch.object(lm2bot.lm2db, "set_demo_offset") as set_off, \
             patch.object(lm2bot.tg, "send_msg",
                          side_effect=lambda chat_id, text, keyboard=None: sent.append(text)):
            lm2bot._handle_command(100, 100, {"id": 100}, "/nextday")
        set_off.assert_not_called()
        self.assertTrue(any("chỉ dùng cho lớp demo" in t for t in sent))

    def test_nextday_demo_disabled(self):
        sent = []
        with patch.object(lm2bot.lm2db, "is_teacher", return_value=False), \
             patch.object(lm2bot.lm2db, "get_student",
                          return_value={"user_id": 100, "onboarding_done": True, "lang": "vi"}), \
             patch.object(lm2bot.lm2db, "demo_mode_enabled", return_value=False), \
             patch.object(lm2bot.lm2db, "set_demo_offset") as set_off, \
             patch.object(lm2bot.tg, "send_msg",
                          side_effect=lambda chat_id, text, keyboard=None: sent.append(text)):
            lm2bot._handle_command(100, 100, {"id": 100}, "/nextday")
        set_off.assert_not_called()
        self.assertTrue(any("demo_mode = false" in t for t in sent))

    def test_nextday_demo_day1_to_day2(self):
        today = vn_today()
        student = {"user_id": 100, "onboarding_done": True, "lang": "vi"}
        cycle = {"id": 1, "start_date": today.isoformat(), "knot": "SPEAKING_CONFIDENCE", "status": "active"}
        sent = []
        with patch.object(lm2bot.lm2db, "is_teacher", return_value=False), \
             patch.object(lm2bot.lm2db, "get_student", return_value=student), \
             patch.object(lm2bot.lm2db, "demo_mode_enabled", return_value=True), \
             patch.object(lm2bot.lm2db, "is_demo_student", return_value=True), \
             patch.object(lm2bot.lm2db, "demo_offset", side_effect=[0, 1]), \
             patch.object(lm2bot.lm2db, "set_demo_offset") as set_off, \
             patch.object(lm2bot.lm2db, "today_assignment", return_value=None), \
             patch.object(lm2bot.lm2db, "active_cycle", return_value=cycle), \
             patch.object(lm2bot, "_ensure_assignment", return_value={"day_no": 2}), \
             patch.object(lm2bot, "_daily_message", return_value=("DAY2", [])), \
             patch.object(lm2bot.tg, "send_msg",
                          side_effect=lambda chat_id, text, keyboard=None: sent.append(text)):
            lm2bot._handle_command(100, 100, {"id": 100}, "/nextday")
        set_off.assert_called_once_with(100, 1)
        self.assertTrue(any("Day 2/7" in t and "DAY2" in t for t in sent))

    def test_nextday_demo_day7_to_summary(self):
        today = vn_today()
        student = {"user_id": 100, "onboarding_done": True, "lang": "vi"}
        cycle = {"id": 1, "start_date": today.isoformat(), "knot": "SPEAKING_CONFIDENCE", "status": "active"}
        with patch.object(lm2bot.lm2db, "is_teacher", return_value=False), \
             patch.object(lm2bot.lm2db, "get_student", return_value=student), \
             patch.object(lm2bot.lm2db, "demo_mode_enabled", return_value=True), \
             patch.object(lm2bot.lm2db, "is_demo_student", return_value=True), \
             patch.object(lm2bot.lm2db, "demo_offset", side_effect=[6, 7]), \
             patch.object(lm2bot.lm2db, "set_demo_offset"), \
             patch.object(lm2bot.lm2db, "today_assignment", return_value=None), \
             patch.object(lm2bot.lm2db, "active_cycle", return_value=cycle), \
             patch.object(lm2bot, "_finalize_demo_cycle") as fin:
            lm2bot._handle_command(100, 100, {"id": 100}, "/nextday")
        fin.assert_called_once_with(100, 100, student, cycle)

    def test_sync_demo_sheets_only_demo(self):
        with patch.object(lm2bot.lm2db, "is_demo_student", return_value=True), \
             patch.object(lm2bot.lm2sheets, "process_outbox", return_value={"processed": 1}) as proc, \
             patch.object(lm2bot, "log_event"):
            lm2bot._sync_demo_sheets(100)
        proc.assert_called_once_with(limit=50)
        with patch.object(lm2bot.lm2db, "is_demo_student", return_value=False), \
             patch.object(lm2bot.lm2sheets, "process_outbox") as proc2:
            lm2bot._sync_demo_sheets(101)
        proc2.assert_not_called()

    def test_sync_demo_sheets_swallows_errors(self):
        with patch.object(lm2bot.lm2db, "is_demo_student", return_value=True), \
             patch.object(lm2bot.lm2sheets, "process_outbox", side_effect=RuntimeError("google down")), \
             patch.object(lm2bot, "log_event") as log:
            lm2bot._sync_demo_sheets(100)
        log.assert_called_once()

    def test_enqueue_daily_syncs_demo(self):
        with patch.object(lm2bot.lm2db, "today_assignment", return_value={"class_id": 4}), \
             patch.object(lm2bot.lm2db, "enqueue_daily_record") as enq, \
             patch.object(lm2bot, "_sync_demo_sheets") as sync:
            lm2bot._enqueue_daily_if_exists(100, vn_today())
        enq.assert_called_once()
        sync.assert_called_once_with(100)

    def test_finalize_demo_cycle(self):
        today = vn_today()
        student = {"user_id": 100, "display_name": "Demo", "lang": "vi"}
        cycle = {"id": 1, "start_date": today.isoformat(), "knot": "SPEAKING_CONFIDENCE", "status": "active"}
        sent = []
        with patch.object(lm2bot.lm2db, "today_assignment", return_value=None), \
             patch.object(lm2bot.lm2db, "cycle_statuses", return_value=[]), \
             patch.object(lm2bot.lm2db, "points_total", return_value=10), \
             patch.object(lm2bot.lm2db, "streak_state",
                          return_value={"current_streak": 2, "longest_streak": 2}), \
             patch.object(lm2bot.lm2db, "badges_for", return_value=[]), \
             patch.object(lm2bot.lm2db, "patch_cycle") as patch_cycle, \
             patch.object(lm2bot.lm2report, "day7_summary_text", return_value="SUMMARY"), \
             patch.object(lm2bot.tg, "send_msg",
                          side_effect=lambda chat_id, text, keyboard=None: sent.append((text, keyboard))):
            lm2bot._finalize_demo_cycle(100, 100, student, cycle)
        patch_cycle.assert_called_once()
        self.assertEqual(patch_cycle.call_args[0][1]["status"], "awaiting_next")
        self.assertEqual(sent[0][0], "SUMMARY")
        cbs = [b["callback_data"] for row in sent[0][1] for b in row]
        self.assertTrue(any(c.startswith("nk|") for c in cbs))


if __name__ == "__main__":
    unittest.main()
