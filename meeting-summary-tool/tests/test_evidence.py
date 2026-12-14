"""회의록 대조 기능과 짧은 인용, 날짜 모호성, 수정 및 백업 회귀 검사."""
import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from meeting_summary_tool.evidence import inspect_record
from meeting_summary_tool.io.imports import import_text
from meeting_summary_tool.io.output_writer import markdown
from meeting_summary_tool.models import AudioInput
from meeting_summary_tool.records import clean_record, extract
from meeting_summary_tool.summarize.local import due_date, owner, supported


def make(body="정민: 제가 내일까지 초안을 공유할게요.\n다연: 다음 회의는 화요일로 확정했습니다."):
    return extract(AudioInput(Path("회의.txt"), "문구 검토", "2026-12-31"), import_text(body))


class EvidenceTests(unittest.TestCase):
    def test_complete_evidence_and_private_excerpt(self):
        doc = make()
        audit = inspect_record(doc)
        self.assertEqual((audit["checked"], audit["flagged"]), (4, 0))
        self.assertEqual(audit["groups"]["summary"][0]["ref"], 1)
        self.assertEqual(doc["tasks"][0]["due"], "2027-01-01")
        full = markdown(doc)
        self.assertEqual(full.count("](#line-1)"), 2)
        self.assertEqual(full.count("](#line-2)"), 2)
        self.assertNotIn("#line-", markdown(doc, include_transcript=False))

    def test_source_removed_never_relinked_silently(self):
        doc = make()
        doc["segments"][0]["text"] = "개인 발언을 수정했습니다."
        audit = inspect_record(doc)
        self.assertEqual(audit["flagged"], 2)
        self.assertEqual(audit["groups"]["tasks"][0]["changes"], {})
        self.assertNotIn("](#line-1)", markdown(doc))
        brief = markdown(doc, include_transcript=False)
        self.assertIn("원문과 다른 문장", brief)
        self.assertNotIn("개인 발언", brief)

    def test_wrong_speaker_changed_date_only_propose(self):
        doc = make()
        doc["segments"][0]["speaker"] = "민정"
        doc["date"] = "2027-01-02"
        doc["tasks"][0]["done"] = True
        original = copy.deepcopy(doc)
        task = inspect_record(doc)["groups"]["tasks"][0]
        self.assertEqual(task["changes"], {"owner": "민정", "due": "2027-01-03"})
        self.assertEqual(original, doc)
        self.assertIn("담당자 차이", markdown(doc))
        self.assertTrue(doc["tasks"][0]["done"])

    def test_line_moved_and_backup_rechecked(self):
        doc = make()
        doc["segments"].reverse()
        doc["evidence"] = {"flagged": 0}
        after = clean_record(json.loads(json.dumps(doc)))
        self.assertEqual(inspect_record(after)["groups"]["tasks"][0]["changes"], {"source": 2})
        self.assertNotIn("evidence", after)

    def test_duplicate_text_requires_review(self):
        doc = make()
        doc["segments"] *= 8
        doc["tasks"][0]["source"] = None
        result = inspect_record(doc)
        row = result["groups"]["tasks"][0]
        self.assertEqual(row["count"], 8)
        self.assertEqual(len(row["matches"]), 5)
        self.assertFalse(row["changes"])
        self.assertIsNone(result["groups"]["summary"][0]["ref"])

    def test_explicit_link_distinguishes_speakers(self):
        doc = make("정민: 공유할게요.\n소라: 공유할게요.")
        self.assertEqual([r["ref"] for r in inspect_record(doc)["groups"]["tasks"]], [1, 2])
        self.assertEqual([r["owner"] for r in doc["tasks"]], ["정민", "소라"])

    def test_whitespace_and_long_quote(self):
        doc = make("정민: " + "자료 " * 300 + "  공유할게요.")
        self.assertIn("공유할게요.", doc["summary"])
        self.assertEqual(inspect_record(doc)["flagged"], 0)

    def test_model_cannot_split_away_negation_or_borrow_another_owner(self):
        payload = {
            "summary": "예산을 확정했습니다.",
            "decisions": [{"text": "확정했습니다.", "source": 1}],
            "action_items": [
                {"source": 1, "text": "제가 공유할게요"},
                {"source": 2, "text": "제가 내일까지 공유할게요.", "owner": "민지",
                 "due_date": "2027-04-01"},
                {"source": 2, "text": "제가 내일까지 공유할게요."},
            ],
        }
        body = "정민: 제가 공유할게요? 일단 보류합니다.\n소라: 민지 일정은 2027-04-01입니다. 제가 내일까지 공유할게요."
        with patch("meeting_summary_tool.summarize.backend.OllamaSummaryProvider.generate",
                   return_value=json.dumps(payload)):
            rec = extract(AudioInput(Path("회의.txt"), "예제", "2026-12-31"),
                          import_text(body), ollama="local")
        self.assertNotIn("예산", rec["summary"])
        self.assertFalse(rec["decisions"])
        self.assertEqual(len(rec["tasks"]), 1)
        self.assertEqual((rec["tasks"][0]["owner"], rec["tasks"][0]["due"]), ("", ""))
        self.assertTrue(rec["warnings"])

    def test_ambiguous_owner_or_date_left_unset(self):
        for phrase in ("오늘 또는 내일까지", "2027-01-02에서 2027-02-03까지",
                       "다음 주 월요일 또는 금요일", "내일 아니면 12월 31일"):
            self.assertIsNone(due_date(phrase, "2026-12-31"))
        for phrase in ("담당자: 미정", "담당자: 주희, 민수", "@소라 @민지 확인해 주세요.",
                       "우리 함께 공유할게요.", "민지님과 소라님이 공유할게요."):
            self.assertIsNone(owner(phrase, "발표자"))

    def test_no_hypothetical_or_tentative_commitments(self):
        for phrase in ("만약 통과하면 공유할게요.", "확인할게요？", "If approved, I will share the draft.",
                       "I will send the proposed timeline if confirmed."):
            self.assertFalse(supported(phrase, "tasks"))
        self.assertTrue(supported("화면 공유할게요.", "tasks"))

    def test_large_transcript_last_line(self):
        doc = make()
        common = doc["segments"][1]
        doc["segments"] = [common] * 9999 + [doc["segments"][0]]
        self.assertEqual(inspect_record(doc)["groups"]["tasks"][0]["changes"], {"source": 10000})
