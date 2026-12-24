import re
import unittest
from datetime import datetime, timezone
from pathlib import Path

from mary import content
from mary.core import UTC, vn_dt
from mary.i18n import t

ROOT = Path(__file__).resolve().parent.parent


class TestTimezone(unittest.TestCase):
    def test_vn_boundary(self):
        # 23:59:59 GMT+7 van la ngay 24
        d = vn_dt("2026-12-24T23:59:59+07:00")
        self.assertEqual(d.date().isoformat(), "2026-12-24")
        # 17:00 UTC = 00:00 GMT+7 ngay 25
        d2 = vn_dt(datetime(2026, 12, 24, 17, 0, tzinfo=timezone.utc))
        self.assertEqual(d2.date().isoformat(), "2026-12-25")
        # naive datetime duoc coi la UTC (giong core cu)
        d3 = vn_dt(datetime(2026, 12, 24, 17, 0))
        self.assertEqual(d3.date().isoformat(), "2026-12-25")


class TestNoAI(unittest.TestCase):
    FORBIDDEN = [
        r"from\s+\.\s*.*\bai\b", r"import\s+.*\bai\b", r"mary\.ai", r"\bLLM_",
        r"deepseek", r"openai", r"gemini", r"chat/completions", r"api\.deepseek",
    ]

    def _files(self):
        paths = list((ROOT / "mary").glob("lm2*.py"))
        paths += [ROOT / "api" / "webhook.py", ROOT / "api" / "cron.py", ROOT / "api" / "admin.py"]
        return paths

    def test_new_workflow_no_ai(self):
        pattern = re.compile("|".join(self.FORBIDDEN), re.I)
        for path in self._files():
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(pattern.search(text), f"AI reference in {path}")

    def test_entrypoints_do_not_import_legacy_bot(self):
        for name in ("webhook.py", "cron.py", "admin.py"):
            text = (ROOT / "api" / name).read_text(encoding="utf-8")
            for legacy in ("mary.bot", "mary.daily", "mary.engine", "mary.report", "mary.demo", "mary.ai"):
                self.assertNotIn(legacy, text, f"{name} imports {legacy}")

    def test_i18n_default_vi(self):
        self.assertIn("Hôm nay bạn đã làm được việc nào", t("vi", "lm2.tick.prompt"))
        # fallback vi khi thieu key en/ru
        self.assertIn("Hôm nay bạn đã làm được việc nào", t("en", "lm2.tick.prompt"))
        self.assertIn("Hôm nay bạn đã làm được việc nào", t("ru", "lm2.tick.prompt"))

    def test_curriculum_bot_texts_no_ai_terms(self):
        for task in content.curriculum()["tasks"]:
            text = task["bot_title"] + " " + task["bot_description"]
            self.assertIsNone(re.search(r"\bAI\b", text), task["id"])
            self.assertIsNone(re.search(r"prompt", text, re.I), task["id"])


if __name__ == "__main__":
    unittest.main()
