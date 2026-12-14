import unittest

from scripts.check_transcript import distance, evaluate, units


class TranscriptCheckTests(unittest.TestCase):
    def test_error_units(self):
        self.assertEqual(units("가 나 다!", "chars"), list("가나다"))
        self.assertEqual(units("Don't, DON’T…", "words"), ["don't", "don't"])
        self.assertEqual(distance("kitten", "sitting"), 3)
        self.assertEqual(distance("가나", ""), 2)

    def test_only_spoken_content(self):
        doc = {"schema": "meeting-book/1", "summary": "누락",
               "segments": [{"speaker": "주원", "text": "내일"}, {"text": "할게요."}]}
        self.assertEqual(evaluate("내일 할래요!", doc, "chars"), (1, 5))
        self.assertEqual(evaluate("내일 할래요!", doc, "words"), (1, 2))
        with self.assertRaises(ValueError):
            evaluate("", doc, "words")
        with self.assertRaises(ValueError):
            evaluate("사과", {}, "words")
