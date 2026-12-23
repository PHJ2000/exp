"""회의 입력과 요약 실패 시 실제로 사용한 경로를 확인한다."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from meeting_summary_tool.cli import build_audio_input_from_args, build_parser
from meeting_summary_tool.io.imports import import_text
from meeting_summary_tool.models import TranscriptDocument, TranscriptSegment
from meeting_summary_tool.stt import transcribe
from meeting_summary_tool.summarize.backend import (
    MockSummaryProvider,
    SummaryBackend,
    SummaryBackendConfig,
    SummaryRequest,
)


class InputTests(unittest.TestCase):
    def test_cli_and_transcriber_resolve_home_to_same_file(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "회의.wav"
            source.write_bytes(b"test")
            model = Mock()
            row = SimpleNamespace(text="안녕하세요", start=0, end=1)
            model.transcribe.return_value = ([row], SimpleNamespace(language="ko"))
            with (
                patch.dict(os.environ, {"HOME": temp, "USERPROFILE": temp}),
                patch.object(transcribe, "_load_whisper_model", return_value=model),
                patch.object(
                    transcribe, "_audio_chunks", return_value=[(0, range(16000), 1)]
                ) as chunks,
            ):
                raw = "~/회의.wav"
                args = build_parser().parse_args(["--input", raw])
                cli_path = build_audio_input_from_args(args).audio_path
                doc = transcribe.transcribe_audio(raw, offline=True)
                self.assertEqual(cli_path, source.resolve())
                self.assertEqual(doc.source_file, cli_path)
                self.assertEqual(chunks.call_args.args[0], cli_path)
                self.assertEqual(doc.render_text(), "안녕하세요")


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.doc = import_text("일정 확정입니다.\n민수: 내일 공유할게요.")
        self.request = SummaryRequest(self.doc, "test")
        self.failed = Mock()
        self.failed.name = "첫 번째"
        self.failed.generate.side_effect = RuntimeError("회의 비공개 원문")

    def test_old_option_cannot_inject_a_mock_on_failure(self):
        with self.assertWarnsRegex(DeprecationWarning, "use_mock_fallback"):
            config = SummaryBackendConfig([self.failed], True, "제목")
        with patch.object(MockSummaryProvider, "generate") as generate:
            result = SummaryBackend(config).summarize(self.request)
            generate.assert_not_called()
        self.assertEqual(result.provider, "local")
        self.assertTrue(result.fallback_used)
        self.assertEqual(result.action_items[0].owner, "민수")
        self.assertNotIn("회의 비공개 원문", str(result.warnings))
        self.assertTrue(json.loads(json.dumps(result.to_json_dict()))["fallback_used"])

    def test_second_provider_does_not_report_a_local_excerpt(self):
        provider = Mock()
        provider.name = "두 번째"
        provider.generate.return_value = '{"summary":"일정 확정입니다."}'
        config = SummaryBackendConfig([self.failed, provider])
        result = SummaryBackend(config).summarize(self.request)
        self.assertEqual(result.provider, provider.name)
        self.assertTrue(result.fallback_used)
        self.assertNotIn("원문 발췌", str(result.warnings))
        prompt = provider.generate.call_args.args[1][-1].content
        self.assertIn(self.doc.render_text(numbered=True), prompt)
        self.assertIn("[2] ", prompt)

    def test_local_limit_warning_is_not_a_provider_failure(self):
        with patch(
            "meeting_summary_tool.summarize.backend.from_transcript",
            return_value=("발췌", [None] * 200, []),
        ):
            result = SummaryBackend().summarize(self.request)
        self.assertTrue(result.warnings)
        self.assertFalse(result.fallback_used)

    def test_unsupported_summary_is_marked_as_replaced(self):
        provider = Mock()
        provider.name = "시험"
        provider.generate.return_value = '{"summary":"원문에 없는 주장"}'
        result = SummaryBackend(SummaryBackendConfig([provider])).summarize(
            self.request
        )
        self.assertTrue(result.fallback_used)
        self.assertNotIn("원문에 없는 주장", result.summary)

    def test_explicit_mock_uses_a_real_line_and_rejects_empty_segments(self):
        self.request.model_provider = "mock"
        result = SummaryBackend().summarize(self.request)
        self.assertEqual(
            (result.provider, result.summary), ("mock", "일정 확정입니다.")
        )
        self.request.transcript = TranscriptDocument(
            Path("empty"), [TranscriptSegment(" ")]
        )
        with self.assertRaisesRegex(ValueError, "비었"):
            SummaryBackend().summarize(self.request)
