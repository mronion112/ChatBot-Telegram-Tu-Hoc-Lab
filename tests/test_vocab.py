import unittest

from mary import content


class TestVocabulary(unittest.TestCase):
    def test_count_and_levels(self):
        words = content.vocabulary_words()
        self.assertEqual(len(words), 1000)
        counts = {}
        for w in words:
            counts[w["cefr"]] = counts.get(w["cefr"], 0) + 1
        self.assertEqual(counts, {"A1": 250, "A2": 250, "B1": 250, "B2": 150, "C1": 100})

    def test_fields_present(self):
        words = content.vocabulary_words()
        self.assertEqual(len({w["word"] for w in words}), 1000)
        for w in words:
            self.assertIn(w["cefr"], ["A1", "A2", "B1", "B2", "C1"])
            self.assertTrue(w["word"].strip())
            self.assertTrue(w["meaning_vi"].strip())
            self.assertTrue(w["pos"].strip())
            self.assertTrue(w["ipa"].strip())

    def test_source_metadata(self):
        meta = content.vocabulary()["source_metadata"]
        self.assertIn("cefr_pos", meta)
        self.assertIn("meaning_ipa", meta)
        self.assertIn("frequency_priority", meta)
        self.assertIn("minto-dictionary", meta["cefr_pos"]["url"])

    def test_filter_by_level(self):
        a1 = content.vocab_words_for_level("A1")
        self.assertEqual(len(a1), 250)
        self.assertTrue(all(w["cefr"] == "A1" for w in a1))


if __name__ == "__main__":
    unittest.main()
