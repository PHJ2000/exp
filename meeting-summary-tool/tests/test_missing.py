"""누락 후보와 기한 검토. 사용자가 수정해 둔 문서는 쓰지 않는다."""
import copy
import unittest

from meeting_summary_tool.evidence import find_missing, inspect_record
from meeting_summary_tool.records import clean_record


def record(lines):
    return clean_record({
        "schema": "meeting-book/1", "title": "간담회", "date": "2026-12-14",
        "segments": [{"speaker": name, "text": text} for name, text in lines],
        "attendees": [], "summary": "", "tasks": [], "decisions": [],
    })


class MissingTests(unittest.TestCase):
    def test_preview_and_add_are_separate(self):
        r = record([
            ("지윤", "금요일에 열기로 했습니다. 제가 내일까지 링크를 공유할게요."),
            ("민지", "이건 보류하기로 했습니다."),
            ("민지", "금요일까지 연락할게요?"),
        ])
        original = copy.deepcopy(r)
        result = find_missing(r)
        self.assertEqual(r, original)
        self.assertFalse(result["more"])
        first, second = result["items"]
        self.assertEqual(first["group"], "decisions")
        self.assertEqual(first["entry"]["source"], 1)
        self.assertEqual(second["entry"], {
            "text": "제가 내일까지 링크를 공유할게요.", "source": 1,
            "owner": "지윤", "due": "2026-12-15", "done": False,
        })
        r["tasks"].append(second["entry"])
        self.assertEqual(find_missing(clean_record(r))["items"], [first])
        self.assertEqual(inspect_record(r)["flagged"], 0)

    def test_same_speaker_dedup_and_possible_manual_paraphrase(self):
        r = record([
            ("지윤", "수정할게요."), ("지윤", "수정할게요."),
            ("민지", "수정할게요."),
        ])
        self.assertEqual(len(find_missing(r)["items"]), 2)
        r["tasks"].append({"text": "수정할게요.", "source": 1})
        self.assertEqual(find_missing(r)["items"][0]["entry"]["owner"], "민지")
        r["tasks"].append({"text": "수정하기", "source": 3})
        self.assertTrue(find_missing(r)["items"][0]["alreadyLinked"])
        r["tasks"] = [{"text": "수정할게요.", "source": None}]
        self.assertFalse(find_missing(r)["items"])

    def test_bounded_batch_and_speaker_privacy(self):
        r = record([("주원", f"{i}번을 점검할게요.") for i in range(10000)])
        result = find_missing(r)
        self.assertEqual(len(result["items"]), 80)
        self.assertTrue(result["more"])
        r["tasks"] = [i["entry"] for i in result["items"]]
        self.assertEqual(find_missing(r)["items"][0]["entry"]["source"], 81)
