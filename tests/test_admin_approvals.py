import unittest
from unittest.mock import patch

from mary import lm2admin, lm2bot, lm2db


class TestAdminApprovals(unittest.TestCase):
    def setUp(self):
        self.user = {"id": "u1", "email": "admin@example.com"}

    def test_pending_view_enriches(self):
        with patch.object(lm2db, "pending_memberships", return_value=[
                   {"id": 5, "user_id": 100, "class_id": 4, "joined_at": "2026-12-25"}]), \
             patch.object(lm2db, "students_by_ids", return_value={100: {"display_name": "Onion", "username": "onion"}}), \
             patch.object(lm2db, "classes_by_ids", return_value={4: {"name": "Class Demo"}}):
            res = lm2admin._pending_view()
        self.assertTrue(res["ok"])
        self.assertEqual(res["pending"][0]["membership_id"], 5)
        self.assertEqual(res["pending"][0]["class_name"], "Class Demo")

    def test_approve_pending_starts_cycle_and_register_log(self):
        row = {"id": 5, "user_id": 100, "class_id": 4}
        student = {"user_id": 100, "display_name": "Onion", "knot": "USING_EXPRESSIONS",
                   "cefr_level": "B1", "reminder_time": "07:00", "lang": "vi"}
        with patch.object(lm2db, "get_class", return_value={"id": 4, "name": "Class Demo", "active": True}), \
             patch.object(lm2db, "pending_memberships", return_value=[row]), \
             patch.object(lm2db, "get_student", return_value=student), \
             patch.object(lm2db, "set_membership_approved") as set_approved, \
             patch.object(lm2db, "save_student") as save_student, \
             patch.object(lm2db, "active_cycle", return_value=None), \
             patch.object(lm2db, "rpc", return_value={"ok": True, "cycle_id": 10}) as rpc, \
             patch.object(lm2db, "insert_event", return_value={"id": 9}) as ins_event, \
             patch.object(lm2admin, "_enqueue_register_log") as enq, \
             patch.object(lm2admin, "_notify_student") as notify, \
             patch.object(lm2admin, "_audit") as audit:
            res = lm2admin._approve_pending(self.user, {"membership_id": 5})
        self.assertTrue(res["ok"])
        set_approved.assert_called_once_with(5, True)
        save_student.assert_called_once_with(100, {"onboarding_done": True, "active": True})
        rpc.assert_called_once()
        self.assertEqual(rpc.call_args[0][0], "lm2_rpc_start_cycle")
        ins_event.assert_called_once()
        self.assertEqual(ins_event.call_args[0][1], "REGISTERED")
        enq.assert_called_once()
        notify.assert_called_once()
        audit.assert_called_once()

    def test_approve_pending_missing(self):
        with patch.object(lm2db, "pending_memberships", return_value=[]):
            res = lm2admin._approve_pending(self.user, {"membership_id": 99})
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "pending_not_found")

    def test_approve_all_and_reject(self):
        rows = [{"id": 1, "user_id": 100, "class_id": 4}, {"id": 2, "user_id": 101, "class_id": 4}]
        with patch.object(lm2db, "pending_memberships", return_value=rows), \
             patch.object(lm2admin, "_approve_membership_row", return_value={"ok": True}) as approve, \
             patch.object(lm2admin, "_audit"):
            res = lm2admin._approve_all_pending(self.user, {})
        self.assertEqual(res["approved"], 2)
        self.assertEqual(approve.call_count, 2)
        with patch.object(lm2db, "pending_memberships", return_value=[rows[0]]), \
             patch.object(lm2db, "get_class", return_value={"name": "Class Demo"}), \
             patch.object(lm2db, "set_membership_approved") as set_approved, \
             patch.object(lm2db, "save_student") as save_student, \
             patch.object(lm2admin, "_notify_student"), \
             patch.object(lm2admin, "_audit"):
            res = lm2admin._reject_pending(self.user, {"membership_id": 1})
        self.assertTrue(res["ok"])
        set_approved.assert_called_once_with(1, False)
        save_student.assert_called_once_with(100, {"onboarding_done": False})

    def test_add_student_direct_approved(self):
        with patch.object(lm2db, "get_class", return_value={"id": 4, "name": "Class Demo", "active": True}), \
             patch.object(lm2db, "get_student", return_value=None), \
             patch.object(lm2db, "save_student") as save_student, \
             patch.object(lm2db, "add_membership") as add_mem, \
             patch.object(lm2db, "active_cycle", return_value=None), \
             patch.object(lm2db, "rpc", return_value={"ok": True}), \
             patch.object(lm2db, "insert_event", return_value={"id": 8}), \
             patch.object(lm2admin, "_enqueue_register_log") as enq, \
             patch.object(lm2admin, "_notify_student"), \
             patch.object(lm2admin, "_audit"):
            res = lm2admin._add_student(self.user, {
                "user_id": 100, "display_name": "Onion", "class_id": 4,
                "cefr_level": "B1", "knot": "USING_EXPRESSIONS", "reminder_time": "07:00",
            })
        self.assertTrue(res["ok"])
        add_mem.assert_called_once_with(100, 4, approved=True)
        save_student.assert_called_once()
        enq.assert_called_once()
        self.assertEqual(save_student.call_args[0][1]["onboarding_done"], True)

    def test_add_student_validation(self):
        with patch.object(lm2db, "get_class", return_value={"id": 4, "active": True}), \
             patch.object(lm2db, "get_student", return_value=None):
            res = lm2admin._add_student(self.user, {
                "user_id": 100, "class_id": 4, "cefr_level": "Z9", "knot": "USING_EXPRESSIONS",
            })
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "invalid_cefr")

    def test_create_class_success_and_duplicate(self):
        with patch.object(lm2db, "class_name_exists", return_value=False), \
             patch.object(lm2admin, "sb_select_one", return_value=None), \
             patch.object(lm2db, "rpc", return_value={"ok": True, "class_id": 9}) as rpc, \
             patch.object(lm2db, "enqueue_outbox") as outbox, \
             patch.object(lm2db, "insert_event") as ins_event, \
             patch.object(lm2admin, "_audit"):
            res = lm2admin._create_class(self.user, {"name": "Class 2026-4", "teacher_id": 123})
        self.assertTrue(res["ok"])
        self.assertEqual(res["class_id"], 9)
        self.assertEqual(rpc.call_args[0][0], "lm2_rpc_create_class")
        outbox.assert_called_once()
        ins_event.assert_called_once()
        with patch.object(lm2db, "class_name_exists", return_value=True):
            res = lm2admin._create_class(self.user, {"name": "Class 2026-4"})
        self.assertEqual(res["error"], "duplicate_name")

    def test_transfer_request_create_and_approve(self):
        with patch.object(lm2db, "get_student", return_value={"user_id": 100, "active": True}), \
             patch.object(lm2db, "approved_membership", return_value={"class_id": 1}), \
             patch.object(lm2db, "get_class", return_value={"id": 2, "active": True}), \
             patch.object(lm2admin, "sb_select_one", return_value=None), \
             patch.object(lm2admin, "sb_insert", return_value=[{"id": 7}]), \
             patch.object(lm2admin, "_audit"):
            res = lm2admin._create_transfer_request(self.user, {
                "user_id": 100, "to_class_id": 2, "reason": "muon doi lop",
            })
        self.assertTrue(res["ok"])
        self.assertEqual(res["request_id"], 7)
        with patch.object(lm2admin, "sb_select", return_value=[{
                "id": 7, "user_id": 100, "to_class_id": 2, "status": "pending", "reason": "muon doi lop"}]), \
             patch.object(lm2admin, "_change_class_impl", return_value={
                 "ok": True, "from_class": "A", "to_class": "B"}) as change, \
             patch.object(lm2admin, "sb_patch") as patch_row, \
             patch.object(lm2admin, "_audit"):
            res = lm2admin._approve_transfer_request(self.user, {"request_id": 7})
        self.assertTrue(res["ok"])
        change.assert_called_once()
        self.assertEqual(patch_row.call_args[0][2]["status"], "approved")

    def test_change_student_class_direct(self):
        with patch.object(lm2db, "get_student", return_value={"user_id": 100, "active": True, "display_name": "Onion"}), \
             patch.object(lm2db, "approved_membership", return_value={"class_id": 1}), \
             patch.object(lm2db, "get_class", return_value={"id": 2, "active": True}), \
             patch.object(lm2db, "rpc", return_value={"ok": True, "event_id": 12, "from_name": "A", "to_name": "B",
                                                      "from_class_id": 1}), \
             patch.object(lm2db, "event_by_id", return_value={"id": 12}), \
             patch.object(lm2admin, "_enqueue_register_log") as enq, \
             patch.object(lm2admin, "_audit"):
            res = lm2admin._change_student_class(self.user, {"user_id": 100, "to_class_id": 2})
        self.assertTrue(res["ok"])
        self.assertEqual(res["to_class"], "B")
        enq.assert_called_once()

    def test_set_demo_mode(self):
        with patch.object(lm2db, "set_demo_mode") as set_mode, patch.object(lm2admin, "_audit"):
            res = lm2admin._set_demo_mode(self.user, {"enabled": "false"})
        self.assertFalse(res["demo_mode"])
        set_mode.assert_called_once_with(False)


class TestPendingFlow(unittest.TestCase):
    def test_finish_onboarding_creates_pending_membership(self):
        sent = []
        payload = {"class_id": 4, "class_name": "Class Demo", "display_name": "Onion",
                   "cefr_level": "B1", "knot": "USING_EXPRESSIONS", "reminder_time": "07:00"}
        with patch.object(lm2db, "get_student", return_value=None), \
             patch.object(lm2db, "get_class", return_value={"id": 4, "name": "Class Demo", "active": True}), \
             patch.object(lm2db, "save_student") as save_student, \
             patch.object(lm2db, "add_membership") as add_mem, \
             patch.object(lm2db, "rpc") as rpc, \
             patch.object(lm2db, "clear_session"), \
             patch.object(lm2bot.tg, "send_msg",
                          side_effect=lambda chat_id, text, keyboard=None: sent.append(text)):
            lm2bot._finish_onboarding(100, 100, {"id": 100, "username": "onion"}, payload, None)
        add_mem.assert_called_once_with(100, 4, approved=False)
        rpc.assert_not_called()
        self.assertTrue(any("Đã gửi đăng ký" in t for t in sent))

    def test_show_today_pending_message(self):
        student = {"user_id": 100, "onboarding_done": True, "lang": "vi"}
        with patch.object(lm2db, "get_student", return_value=student), \
             patch.object(lm2db, "active_membership", return_value={"class_id": 4, "approved": False}), \
             patch.object(lm2db, "get_class", return_value={"id": 4, "name": "Class Demo"}), \
             patch.object(lm2db, "today_assignment") as today_asg, \
             patch.object(lm2bot.tg, "send_msg") as send:
            lm2bot.show_today(100, 100)
        today_asg.assert_not_called()
        self.assertIn("Đã gửi đăng ký vào lớp Class Demo", send.call_args[0][1])

    def test_demo_mode_helpers(self):
        with patch.object(lm2db, "get_state", return_value=None), \
             patch.object(lm2db.content, "settings", return_value={"demo_mode": True}):
            self.assertTrue(lm2db.demo_mode_enabled())
        with patch.object(lm2db, "get_state", return_value=False):
            self.assertFalse(lm2db.is_demo_class({"id": 4}))
        with patch.object(lm2db, "get_state", return_value=0):
            self.assertEqual(lm2db.demo_offset(100), 0)


if __name__ == "__main__":
    unittest.main()
