import unittest
from unittest.mock import patch

from mary import lm2bot


class TestRoleRouting(unittest.TestCase):
    def _cmd(self, text, uid=100):
        sent = []
        with patch.object(lm2bot.tg, "send_msg", side_effect=lambda chat_id, t, keyboard=None: sent.append((t, keyboard))):
            lm2bot._handle_command(uid, uid, {"id": uid}, text)
        return sent

    def test_teacher_start_uses_student_flow(self):
        with patch.object(lm2bot.lm2db, "is_teacher", return_value=True), \
             patch.object(lm2bot.lm2db, "get_student", return_value={"onboarding_done": True, "lang": "vi"}), \
             patch.object(lm2bot, "_student_entry") as student_entry, \
             patch.object(lm2bot, "_teacher_dashboard") as teacher_dash:
            lm2bot._handle_command(100, 100, {"id": 100}, "/start")
        student_entry.assert_called_once()
        teacher_dash.assert_not_called()

    def test_teacher_can_use_student_commands(self):
        with patch.object(lm2bot.lm2db, "is_teacher", return_value=True), \
             patch.object(lm2bot.lm2db, "get_student", return_value={"onboarding_done": True, "lang": "vi"}), \
             patch.object(lm2bot, "show_today") as show_today, \
             patch.object(lm2bot, "show_progress") as show_progress, \
             patch.object(lm2bot, "_vocab_menu") as vocab_menu:
            lm2bot._handle_command(100, 100, {"id": 100}, "/today")
            lm2bot._handle_command(100, 100, {"id": 100}, "/progress")
            lm2bot._handle_command(100, 100, {"id": 100}, "/vocab")
        show_today.assert_called_once()
        show_progress.assert_called_once()
        vocab_menu.assert_called_once()

    def test_teacher_menu_and_teacher_command(self):
        with patch.object(lm2bot.lm2db, "is_teacher", return_value=True), \
             patch.object(lm2bot.lm2db, "get_student", return_value={"onboarding_done": True, "lang": "vi"}), \
             patch.object(lm2bot, "student_dashboard") as sd, \
             patch.object(lm2bot, "_teacher_dashboard") as td:
            lm2bot._handle_command(100, 100, {"id": 100}, "/menu")
            sd.assert_called_once(); td.assert_not_called()
            lm2bot._handle_command(100, 100, {"id": 100}, "/teacher")
            td.assert_called_once()

    def test_teacher_menu_without_student_profile(self):
        with patch.object(lm2bot.lm2db, "is_teacher", return_value=True), \
             patch.object(lm2bot.lm2db, "get_student", return_value=None), \
             patch.object(lm2bot, "_teacher_dashboard") as td:
            lm2bot._handle_command(100, 100, {"id": 100}, "/menu")
        td.assert_called_once()

    def test_teacher_commands_require_teacher_role(self):
        with patch.object(lm2bot.lm2db, "is_teacher", return_value=False), \
             patch.object(lm2bot.lm2db, "get_student", return_value={"onboarding_done": True, "lang": "vi"}), \
             patch.object(lm2bot, "_teacher_class_picker") as picker:
            sent = self._cmd("/report")
            self._cmd("/move_student")
        picker.assert_not_called()
        self.assertTrue(any("không có quyền" in t for t, _ in sent))

    def test_teacher_report_command_allowed(self):
        with patch.object(lm2bot.lm2db, "is_teacher", return_value=True), \
             patch.object(lm2bot.lm2db, "get_student", return_value={"onboarding_done": True, "lang": "vi"}), \
             patch.object(lm2bot, "_teacher_class_picker") as picker:
            lm2bot._handle_command(100, 100, {"id": 100}, "/report")
        picker.assert_called_once()
        self.assertEqual(picker.call_args[0][3], "tc|rep")

    def test_teacher_mutation_commands_are_web_only(self):
        for command in ("/createclass", "/move_student"):
            with patch.object(lm2bot.lm2db, "is_teacher", return_value=True), \
                 patch.object(lm2bot.lm2db, "get_student", return_value={"onboarding_done": True, "lang": "vi"}), \
                 patch.object(lm2bot.tg, "send_msg",
                              side_effect=lambda chat_id, t, keyboard=None: sent.append((t, keyboard))):
                sent = []
                lm2bot._handle_command(100, 100, {"id": 100}, command)
            self.assertTrue(any("website Super Admin" in t for t, _ in sent), command)

    def test_teacher_mutation_callbacks_are_web_only(self):
        cb = {
            "id": "cb1", "from": {"id": 100},
            "message": {"chat": {"id": 100, "type": "private"}},
            "data": "tc|move",
        }
        sent = []
        with patch.object(lm2bot.tg, "answer_cb"), \
             patch.object(lm2bot.lm2db, "is_teacher", return_value=True), \
             patch.object(lm2bot.lm2db, "get_student", return_value={"onboarding_done": True, "lang": "vi"}), \
             patch.object(lm2bot.tg, "send_msg",
                          side_effect=lambda chat_id, t, keyboard=None: sent.append(t)):
            lm2bot._handle_callback(cb)
        self.assertTrue(any("website Super Admin" in t for t in sent))

    def test_teacher_plain_text_saves_note_like_student(self):
        msg = {"chat": {"id": 100, "type": "private"}, "text": "ghi chú thử"}
        with patch.object(lm2bot.lm2db, "get_session", return_value=None), \
             patch.object(lm2bot.lm2db, "get_student", return_value={"onboarding_done": True, "lang": "vi"}), \
             patch.object(lm2bot.lm2db, "is_teacher", return_value=True), \
             patch.object(lm2bot, "_save_note_from_text") as save_note:
            lm2bot._handle_private_message(msg, {"id": 100})
        save_note.assert_called_once()

    def test_student_entry_onboarded_and_new(self):
        with patch.object(lm2bot.lm2db, "get_student", return_value={"user_id": 100, "onboarding_done": True, "lang": "vi"}), \
             patch.object(lm2bot, "student_dashboard") as sdb:
            lm2bot._student_entry(100, 100, 5)
        sdb.assert_called_once_with(100, 100, 5)
        sent = []
        with patch.object(lm2bot.lm2db, "get_student", return_value=None), \
             patch.object(lm2bot.lm2db, "set_session") as set_sess, \
             patch.object(lm2bot.tg, "send_msg",
                          side_effect=lambda chat_id, text, keyboard=None: sent.append((text, keyboard))):
            lm2bot._student_entry(100, 100, None)
        set_sess.assert_called_once_with(100, "ob_privacy", {})
        self.assertTrue(sent and sent[0][1][0][0]["callback_data"] == "ob|agree")

    def _cb(self, data, uid=100, teacher=True, student_onboarded=True):
        answers = []
        cb = {
            "id": "cb1",
            "from": {"id": uid},
            "message": {"message_id": 5, "chat": {"id": uid, "type": "private"}},
            "data": data,
        }
        with patch.object(lm2bot.tg, "answer_cb",
                          side_effect=lambda *a, **k: answers.append({"args": a, "kwargs": k})), \
             patch.object(lm2bot.lm2db, "is_teacher", return_value=teacher), \
             patch.object(lm2bot.lm2db, "get_student",
                          return_value={"onboarding_done": True, "lang": "vi"} if student_onboarded else None), \
             patch.object(lm2bot, "_student_entry") as se, \
             patch.object(lm2bot, "_teacher_dashboard") as td, \
             patch.object(lm2bot, "student_dashboard") as sdb:
            lm2bot._handle_callback(cb)
        return answers, se, td, sdb

    def test_callback_home_s_stays_student_even_for_teacher(self):
        answers, se, td, sdb = self._cb("home_s", teacher=True, student_onboarded=True)
        se.assert_called_once()
        td.assert_not_called()

    def test_callback_home_t_teacher_only(self):
        answers, se, td, sdb = self._cb("home_t", teacher=True, student_onboarded=True)
        td.assert_called_once()
        se.assert_not_called()
        answers, se, td, sdb = self._cb("home_t", teacher=False, student_onboarded=True)
        td.assert_not_called()
        self.assertTrue(answers and answers[0]["kwargs"].get("alert") is True)

    def test_callback_mode_switches(self):
        answers, se, td, sdb = self._cb("student_open", teacher=True, student_onboarded=True)
        se.assert_called_once(); td.assert_not_called()
        answers, se, td, sdb = self._cb("teacher_open", teacher=True, student_onboarded=True)
        td.assert_called_once(); se.assert_not_called()
        answers, se, td, sdb = self._cb("teacher_open", teacher=False, student_onboarded=True)
        td.assert_not_called()
        self.assertTrue(answers and answers[0]["kwargs"].get("alert") is True)

    def test_callback_legacy_home_prefers_student_if_onboarded(self):
        answers, se, td, sdb = self._cb("home", teacher=True, student_onboarded=True)
        sdb.assert_called_once()
        answers, se, td, sdb = self._cb("home", teacher=True, student_onboarded=False)
        td.assert_called_once()


if __name__ == "__main__":
    unittest.main()
