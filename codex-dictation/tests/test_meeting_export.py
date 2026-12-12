from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from codex_dictation_app_runtime import AppRuntimeMixin
from codex_dictation_settings import APP_NAME, Settings


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "회의.txt"
        self.picker = self.enterContext(
            patch("tkinter.filedialog.asksaveasfilename", return_value=str(self.path))
        )
        self.messages = self.enterContext(
            patch("codex_dictation_app_runtime.messagebox")
        )
        self.app = AppRuntimeMixin()
        self.app.root = Mock()
        self.app.log = Mock()
        self.app._editor_text = Mock(return_value="민지: 내일까지 정리할게요.")

    def test_export_current_only(self):
        self.assertTrue(self.app.export_meeting_text())
        self.assertEqual(self.path.read_text("utf-8"), "민지: 내일까지 정리할게요.\n")
        self.assertNotIn("민지", str(self.app.log.call_args))

    def test_refuses_to_replace(self):
        self.path.write_text("기존 회의", encoding="utf-8")
        self.assertFalse(self.app.export_meeting_text())
        self.messages.showerror.assert_called_once()
        self.assertEqual(self.path.read_text("utf-8"), "기존 회의")

    def test_no_content(self):
        self.app._editor_text.return_value = ""
        self.assertFalse(self.app.export_meeting_text())
        self.picker.assert_not_called()

    def test_review_by_default(self):
        self.assertEqual(APP_NAME, "Codex Dictation")
        self.assertTrue(Settings().review_only)
        self.assertFalse(Settings().always_listen_enabled)
