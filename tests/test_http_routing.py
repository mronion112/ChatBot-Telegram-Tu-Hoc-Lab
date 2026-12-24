import json
import unittest
from unittest.mock import patch

from mary import lm2http


class TestRouting(unittest.TestCase):
    def test_classify_get(self):
        from urllib.parse import parse_qs
        self.assertEqual(lm2http.classify("GET", "/api/webhook", parse_qs("diag=1"), {}), "diag")
        self.assertEqual(lm2http.classify("GET", "/api/admin", parse_qs("action=config"), {}), "admin")
        self.assertEqual(lm2http.classify("GET", "/api/admin", {}, {}), "admin")
        self.assertEqual(lm2http.classify("GET", "/api/admin/", {}, {}), "admin")
        self.assertEqual(lm2http.classify("GET", "/api/cron", {}, {}), "cron")
        self.assertEqual(lm2http.classify("GET", "/api/webhook", parse_qs("cron=1"), {}), "cron")
        self.assertEqual(lm2http.classify("GET", "/api/webhook", parse_qs("job=cron"), {}), "cron")
        self.assertEqual(lm2http.classify("GET", "/api/webhook", {}, {}), "health")
        self.assertEqual(lm2http.classify("GET", "/api/webhook", {}, {"Accept": "text/html"}), "admin")
        with patch.object(lm2http, "CRON_SECRET", "secret"):
            self.assertEqual(
                lm2http.classify("GET", "/api/webhook", {}, {"Authorization": "Bearer secret"}), "cron"
            )
            self.assertEqual(
                lm2http.classify("GET", "/api/webhook", parse_qs("diag=1"), {"Authorization": "Bearer secret"}),
                "diag",
            )

    def test_classify_post(self):
        from urllib.parse import parse_qs
        telegram = {"update_id": 1, "message": {"text": "hi"}}
        self.assertEqual(lm2http.classify("POST", "/api/webhook", {}, {}, telegram), "webhook")
        self.assertEqual(lm2http.classify("POST", "/api/admin", {}, {}, {"action": "overview"}), "admin")
        self.assertEqual(lm2http.classify("POST", "/api/cron", {}, {}, {"action": "seed_all"}), "cron")
        self.assertEqual(lm2http.classify("POST", "/api/webhook", parse_qs("cron=1"), {}, {}), "cron")
        self.assertEqual(lm2http.classify("POST", "/api/webhook", {}, {}, {"action": "overview"}), "admin")
        self.assertEqual(lm2http.classify("POST", "/api/webhook", {}, {}, None), "webhook")
        with patch.object(lm2http, "CRON_SECRET", "secret"):
            self.assertEqual(
                lm2http.classify("POST", "/api/webhook", {}, {"Authorization": "Bearer secret"},
                                 {"action": "seed_all"}),
                "cron",
            )

    def test_handle_admin_html_and_config(self):
        with patch.object(lm2http.lm2admin, "public_config", return_value={"supabase_url": "u", "x": 1}):
            status, ctype, body = lm2http.handle_admin("GET", "/api/admin", {}, b"")
            self.assertEqual(status, 200)
            self.assertIn("text/html", ctype)
            self.assertIn("<html", body.lower())
            status, ctype, body = lm2http.handle_admin("GET", "/api/admin?action=config", {}, b"")
            self.assertEqual(status, 200)
            self.assertIn("application/json", ctype)
            self.assertEqual(json.loads(body)["supabase_url"], "u")

    def test_handle_admin_missing_action_and_bad_body(self):
        status, ctype, body = lm2http.handle_admin("POST", "/api/admin", {}, b"{not json")
        self.assertEqual(status, 400)
        status, ctype, body = lm2http.handle_admin("POST", "/api/admin", {}, b"{}")
        self.assertEqual(status, 400)
        self.assertIn("missing_action", body)

    def test_handle_admin_auth_and_dispatch(self):
        headers = {"Authorization": "Bearer tok"}
        with patch.object(lm2http.lm2admin, "authenticate", return_value=None):
            status, _, _ = lm2http.handle_admin("GET", "/api/admin?action=overview", headers, b"")
            self.assertEqual(status, 401)
        user = {"email": "a@b.c", "id": "u"}
        with patch.object(lm2http.lm2admin, "authenticate", return_value=user), \
             patch.object(lm2http.lm2admin, "is_super_admin", return_value=False):
            status, _, _ = lm2http.handle_admin("GET", "/api/admin?action=overview", headers, b"")
            self.assertEqual(status, 403)
        with patch.object(lm2http.lm2admin, "authenticate", return_value=user), \
             patch.object(lm2http.lm2admin, "is_super_admin", return_value=True), \
             patch.object(lm2http.lm2admin, "dispatch", return_value={"ok": True, "v": 1}) as disp:
            status, _, body = lm2http.handle_admin(
                "POST", "/api/admin", headers, b'{"action":"set_teacher_active","user_id":5,"active":false}'
            )
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["v"], 1)
            disp.assert_called_once()
            args = disp.call_args[0]
            self.assertEqual(args[0], "set_teacher_active")
            self.assertEqual(args[1]["user_id"], 5)
            self.assertFalse(args[1]["active"])
        with patch.object(lm2http.lm2admin, "authenticate", return_value=user), \
             patch.object(lm2http.lm2admin, "is_super_admin", return_value=True), \
             patch.object(lm2http.lm2admin, "dispatch", return_value={"ok": False, "error": "bad"}):
            status, _, _ = lm2http.handle_admin("GET", "/api/admin?action=overview", headers, b"")
            self.assertEqual(status, 400)

    def test_handle_cron(self):
        with patch.object(lm2http, "CRON_SECRET", ""):
            status, payload = lm2http.handle_cron({}, {}, None)
            self.assertEqual(status, 503)
        with patch.object(lm2http, "CRON_SECRET", "secret"):
            status, payload = lm2http.handle_cron({"Authorization": "Bearer wrong"}, {}, None)
            self.assertEqual(status, 401)
            headers = {"Authorization": "Bearer secret"}
            with patch.object(lm2http.lm2cron, "run_cron", return_value={"date": "2026-12-24"}) as rc:
                status, payload = lm2http.handle_cron(headers, {}, None)
                self.assertEqual(status, 200)
                self.assertTrue(payload["ok"])
                self.assertEqual(payload["date"], "2026-12-24")
                rc.assert_called_once()
            with patch.object(lm2http.lm2seed, "seed_all", return_value={"vocab": {"total": 1000}}) as sa:
                status, payload = lm2http.handle_cron(headers, {}, {"action": "seed_all"})
                self.assertEqual(status, 200)
                self.assertIn("seed", payload)
                sa.assert_called_once()
            with patch.object(lm2http.lm2seed, "seed_vocab", return_value={"inserted": 0}):
                status, payload = lm2http.handle_cron(headers, {"action": ["seed_vocab"]}, None)
                self.assertEqual(status, 200)
                self.assertIn("seed", payload)
            with patch.object(lm2http.lm2seed, "seed_mock", side_effect=RuntimeError("boom")):
                status, payload = lm2http.handle_cron(headers, {}, {"action": "seed_mock"})
                self.assertEqual(status, 500)
                self.assertIn("boom", payload["error"])


if __name__ == "__main__":
    unittest.main()
