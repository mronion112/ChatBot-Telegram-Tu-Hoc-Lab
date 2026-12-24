import json
import re
import unittest
from pathlib import Path

from mary import content

ROOT = Path(__file__).resolve().parent.parent


class TestContent(unittest.TestCase):
    def test_curriculum_counts(self):
        data = content.curriculum()
        self.assertEqual(len(data["tasks"]), 105)
        self.assertEqual(len(data["days"]), 7)
        self.assertEqual(data["cefr_levels"], ["A1", "A2", "B1", "B2", "C1"])
        cells = {}
        for t in data["tasks"]:
            cells.setdefault((t["day"], t["knot"]), []).append(t)
        self.assertEqual(len(cells), 35)
        for key, items in cells.items():
            self.assertEqual(len(items), 3, key)
            self.assertEqual(sorted(x["display_order"] for x in items), [1, 2, 3])
        self.assertEqual(len({t["id"] for t in data["tasks"]}), 105)

    def test_knots_and_days(self):
        self.assertEqual(
            content.knot_keys(),
            ["SPEAKING_CONFIDENCE", "USING_EXPRESSIONS", "NO_USAGE_CONTEXT",
             "INCONSISTENT_RHYTHM", "NO_ADJUSTMENT_METHOD"],
        )
        self.assertEqual(content.knot_name("SPEAKING_CONFIDENCE"), "Chưa dám nói")
        self.assertEqual(content.day_info(1)["title_en"], "SEE YOURSELF")
        self.assertEqual(content.day_info(7)["title_en"], "OWN YOUR LEARNING")

    def test_source_text_preserved(self):
        for t in content.curriculum()["tasks"]:
            self.assertTrue(t["source_title"].strip())
            self.assertTrue(t["source_description"].strip())
            self.assertTrue(t["bot_title"].strip())
            self.assertTrue(t["bot_description"].strip())

    def test_no_ai_in_bot_text(self):
        for t in content.curriculum()["tasks"]:
            bot_text = f"{t['bot_title']} {t['bot_description']}"
            self.assertIsNone(re.search(r"\bAI\b", bot_text), t["id"])
            self.assertIsNone(re.search(r"prompt", bot_text, re.I), t["id"])
            self.assertNotIn("ChatGPT", bot_text)
            self.assertNotIn("DeepSeek", bot_text)

    def test_no_ai_adaptations_flagged(self):
        adapted = [t for t in content.curriculum()["tasks"] if t["adaptation_note"]]
        self.assertEqual(len(adapted), 18)
        for t in adapted:
            self.assertTrue(t["adaptation_note"].strip())
            self.assertFalse(t["needs_content_review"])

    def test_task_snapshot(self):
        snap = content.task_snapshot(1, "SPEAKING_CONFIDENCE")
        self.assertEqual(len(snap["task_ids"]), 3)
        self.assertEqual(len(snap["tasks"]), 3)
        for task in snap["tasks"]:
            self.assertTrue(task["id"] and task["title"] and task["description"])

    def test_curriculum_file_exists(self):
        path = ROOT / "content" / "curriculum_v1.json"
        self.assertTrue(path.exists())
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(raw["content_version"], 1)


if __name__ == "__main__":
    unittest.main()
