"""사적인 녹음이나 네트워크 없이 작동하는 회의첩 검사."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from meeting_summary_tool.cli import main
from meeting_summary_tool.io.imports import import_text
from meeting_summary_tool.io.output_writer import markdown, write_unique
from meeting_summary_tool.models import AudioInput
from meeting_summary_tool.pipeline import (
    PipelineExecutionError,
    prepare_pipeline_run,
    run_pipeline,
)
from meeting_summary_tool.records import clean_record, extract, regenerate
from meeting_summary_tool.summarize.backend import SummaryRequest, build_default_backend
from meeting_summary_tool.summarize.local import due_date, from_transcript

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "launch.txt"


def sample():
    doc = import_text(SAMPLE.read_text("utf-8"))
    return extract(AudioInput(SAMPLE, "첫 공개 준비", "2026-12-14"), doc)


class InputTests(unittest.TestCase):
    def test_txt(self):
        doc = import_text(
            "\ufeff[01:02:03.120] 화자 2: 발언입니다.\r\n[소라] 좋아요\n결정: 다음 주에 시작"
        )
        self.assertEqual(
            (doc.segments[0].speaker, doc.segments[0].start_sec), ("화자 2", 3723.12)
        )
        self.assertEqual(doc.segments[1].speaker, "소라")
        self.assertIsNone(doc.segments[2].speaker)

    def test_vtt(self):
        doc = import_text(
            "WEBVTT\n\nNOTE memo\n\n00:12.000 --> 00:15.502 align:start\n<v 민지>제안 &amp; 결론</v>\n",
            "a.vtt",
        )
        self.assertEqual(len(doc.segments), 1)
        self.assertEqual(
            (doc.segments[0].speaker, doc.segments[0].text), ("민지", "제안 & 결론")
        )
        self.assertEqual(doc.duration_sec, 15.502)

    def test_srt(self):
        doc = import_text(
            "1\n00:00:01,100 --> 00:00:02,002\n민수: 한 줄\n두 줄\n", "s.srt"
        )
        self.assertEqual(doc.segments[0].text, "한 줄 두 줄")
        self.assertEqual(doc.segments[0].speaker, "민수")

    def test_voicepad(self):
        body = {
            "schema": "voicepad.captions/1",
            "cues": [{"start_ms": 1, "end_ms": 5000, "text": "은지: 제가 할게요."}],
        }
        row = import_text(json.dumps(body), "voicepad.json").segments[0]
        self.assertEqual((row.speaker, row.start_sec, row.end_sec), ("은지", 0.001, 5))
        body["cues"].append(body["cues"][0])
        with self.assertRaises(ValueError):
            import_text(json.dumps(body), "voicepad.json")

    def test_reject_bad_input(self):
        for filename, body in (
            ("a.txt", "  "),
            ("a.txt", "\0"),
            ("x.vtt", "WEBVTT"),
            ("x.srt", "a"),
            ("x.srt", "00:00:22,000 --> 00:00:01,100\nerr"),
            ("x.json", '{"schema":0}'),
            ("a.pdf", "%PDF"),
            ("m.txt", "가" * 12001),
        ):
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                import_text(body, filename)


class Summaries(unittest.TestCase):
    def test_evidence_and_calendar(self):
        result = sample()
        self.assertEqual({item["source"] for item in result["decisions"]}, {3, 6})
        self.assertEqual(
            [t["due"] for t in result["tasks"]],
            ["2026-12-15", "2026-12-18", "2026-12-21"],
        )
        self.assertEqual(
            [t["owner"] for t in result["tasks"]], ["한결", "소라", "지윤"]
        )
        for item in result["decisions"] + result["tasks"]:
            self.assertIn(item["text"], result["segments"][item["source"] - 1]["text"])
        self.assertEqual(result["attendees"], ["지윤", "한결", "소라"])

    def test_no_fabrication(self):
        for sentence in (
            "안녕하세요.",
            "제가 확인할게요?",
            "요금은 미정입니다.",
            "제안은 아직 확정하지 않았습니다.",
            "작업하지 않겠습니다.",
            "계획을 보류하기로 했습니다.",
            "We have not yet decided.",
        ):
            with self.subTest(sentence=sentence):
                line, d, t = from_transcript(import_text(sentence))
                self.assertEqual((d, t), ([], []))

    def test_english(self):
        _, d, t = from_transcript(
            import_text(
                "Sam: We agreed to publish the draft.\nLee: I will update the team tomorrow."
            ),
            "2026-01-31",
        )
        self.assertEqual(
            (d[0].source, t[0].source, t[0].owner, t[0].due_date),
            (1, 2, "Lee", "2026-02-01"),
        )

    def test_date_boundaries(self):
        for case, expected in (
            ("다음 주 월요일까지", "2027-01-04"),
            ("내일", "2027-01-01"),
            ("이번 주 월요일까지", None),
            ("2026-02-31", None),
            ("2월 3일", None),
            ("기한 없음", None),
        ):
            self.assertEqual(due_date(case, "2026-12-31"), expected)
        self.assertEqual(due_date("내일", "2028-02-28"), "2028-02-29")

    def test_bad_ollama_uses_real_local_fallback(self):
        request = SummaryRequest(
            import_text("첫 인사\n민수: 내일 공유할게요."),
            "test",
            model_provider="ollama",
            model_name="test",
        )
        for result in ("거절", None, "{}"):
            with patch(
                "meeting_summary_tool.summarize.backend.OllamaSummaryProvider.generate",
                return_value=result,
            ):
                out = build_default_backend().summarize(request)
                self.assertTrue(out.fallback_used and out.warnings)
                self.assertEqual(
                    (len(out.decisions), out.action_items[0].owner), (0, "민수")
                )

    def test_ollama_filters_unfounded_content(self):
        body = {
            "summary": "요약",
            "decisions": [{"text": "가짜", "source": 1}],
            "action_items": [
                {"text": "내일 공유할게요.", "source": 1, "owner": "타인"},
                {"text": "거짓", "source": 3},
            ],
        }
        response = Mock()
        response.read.return_value = json.dumps(
            {"message": {"content": json.dumps(body)}}
        ).encode()
        with patch(
            "meeting_summary_tool.summarize.backend.urllib.request.build_opener"
        ) as opener:
            opener.return_value.open.return_value.__enter__.return_value = response
            out = extract(
                AudioInput(SAMPLE), import_text("민수: 내일 공유할게요."), ollama="test"
            )
            req = opener.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(out["provider"], "ollama")
        self.assertEqual(
            (len(out["decisions"]), len(out["tasks"]), out["tasks"][0]["owner"]),
            (0, 1, ""),
        )
        self.assertTrue(out["warnings"])

    def test_regenerate_with_speaker(self):
        doc = sample()
        doc["segments"][3]["speaker"] = "단비"
        doc["segments"][4]["text"] = "미정입니다."
        fresh = regenerate(doc)
        self.assertEqual(fresh["tasks"][0]["owner"], "단비")
        self.assertEqual(len(fresh["tasks"]), 2)


class Export(unittest.TestCase):
    def test_cli_e2e_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            for _ in range(2):
                self.assertEqual(
                    main(
                        [
                            "--input",
                            str(SAMPLE),
                            "--output-dir",
                            tmp,
                            "--json",
                            "--notes",
                            "내부 검토",
                        ]
                    ),
                    0,
                )
            self.assertEqual(len(list(Path(tmp).glob("*.md"))), 2)
            self.assertEqual(len(list(Path(tmp).glob("*.json"))), 2)
            body = next(Path(tmp).glob("*.md")).read_text("utf-8")
            self.assertNotIn(str(SAMPLE.parent), body)
            self.assertIn("내부 검토", body)
            self.assertIn("](#line-4)", body)
            clean_record(json.loads(next(Path(tmp).glob("*.json")).read_text("utf-8")))

    def test_invalid_date_cannot_change_directory(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            self.assertRaises(PipelineExecutionError),
        ):
            run_pipeline(
                prepare_pipeline_run(
                    AudioInput(SAMPLE, meeting_date="../../", output_dir=Path(tmp))
                )
            )

    def test_markdown_escaping_and_redaction(self):
        doc = sample()
        doc["title"] = "<script>테스트</script> 재검토\n---\n날짜"
        doc["segments"][0]["text"] = (
            "<script>원문</script> ![pixel](https://example.invalid)"
        )
        doc["tasks"][0]["done"] = True
        body = markdown(doc)
        self.assertIn("- [x] 한결", body)
        self.assertNotIn("<script>", body)
        self.assertNotIn("![pixel]", body)
        self.assertNotIn("pixel", markdown(doc, include_transcript=False))

    def test_schema_bounds(self):
        for name, value in (
            ("tasks", {}),
            ("date", "2026-13-31"),
            ("title", ""),
            ("reviewed", "false"),
            ("segments", [{"start": float("nan"), "text": "note"}]),
            ("decisions", [{"text": "결정", "source": 999}]),
            ("tasks", [{"text": "할 일", "done": 1}]),
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                clean_record({**sample(), name: value})

    def test_interrupted_write(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch(
                "meeting_summary_tool.io.output_writer.os.fsync", side_effect=OSError
            ),
        ):
            with self.assertRaises(OSError):
                write_unique(Path(tmp) / "abc.md", "body")
            self.assertFalse(list(Path(tmp).iterdir()))
