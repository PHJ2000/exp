from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import codex_dictation_settings as settings
from codex_dictation_diagnostics import create_diagnostic_bundle
from codex_dictation_postedit import OllamaPostEditor, llm_endpoint_allowed
from codex_dictation_utils import read_history_entries, remove_history
from codex_share_safe import export_share_safe_file, mask_share_safe_text
from tests.test_always_listen_regressions import _RuntimeHarness


class PrivacyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / "settings.json"
        self.history = self.root / "history.jsonl"
        self.enterContext(patch.object(settings, "SETTINGS_PATH", self.config))
        self.enterContext(
            patch.object(settings, "ensure_runtime_paths", return_value=None)
        )

    def test_new_settings_do_not_turn_on_mic_output_or_history(self):
        c = settings.load_settings()
        self.assertTrue(c.review_only)
        for attr in (
            "always_listen_enabled",
            "allow_remote_llm",
            "history_enabled",
            "auto_enter",
            "llm_correction_enabled",
        ):
            self.assertFalse(getattr(c, attr))
        self.assertTrue(self.config.is_file())

    def test_corrupt_config_preserved_on_recovery(self):
        self.config.write_bytes(b"{\xc1")
        self.assertTrue(settings.load_settings().review_only)
        self.assertEqual(
            next(self.root.glob("*.invalid-*.json")).read_bytes(), b"{\xc1"
        )
        self.assertTrue(json.loads(self.config.read_bytes())["review_only"])

    def test_wrong_types_do_not_enable_features(self):
        self.config.write_text(
            json.dumps(
                {
                    "always_listen_enabled": "false",
                    "auto_enter": 1,
                    "llm_correction_enabled": {},
                    "input_gain": "NaN",
                    "language": 99,
                    "sample_rate": -8,
                    "audio_profiles": {
                        "bad": {"always_listen_enabled": "yes", "input_gain": False}
                    },
                    "max_record_seconds": "90",
                    "record_hotkey": "Ctrl+shift+f3",
                }
            )
        )
        s = settings.load_settings()
        self.assertFalse(
            s.always_listen_enabled or s.auto_enter or s.llm_correction_enabled
        )
        self.assertEqual(s.input_gain, 1.0)
        self.assertEqual(
            (s.sample_rate, s.language, s.max_record_seconds, s.record_hotkey),
            (16000, "auto", 90, "ctrl+shift+f3"),
        )
        settings.apply_audio_profile(s, s.audio_profiles["bad"])
        self.assertFalse(s.always_listen_enabled)

    def test_config_preserves_explicit_legacy_microphone_setting(self):
        self.config.write_text('{"always_listen_enabled":true,"language":"ko"}')
        s = settings.load_settings()
        self.assertTrue(s.always_listen_enabled)
        self.assertTrue(s.review_only)
        self.assertFalse(s.history_enabled)
        self.assertEqual(s.language, "ko")

    def test_remote_llm_requires_https_and_permission(self):
        for url in ("http://127.0.0.1:11434", "http://localhost", "http://[::1]:11434"):
            self.assertTrue(llm_endpoint_allowed(url, False))
        for url in (
            "https://example.invalid",
            "http://localhost.invalid",
            "http://localhost@elsewhere.invalid",
            "javascript:alert(0)",
        ):
            self.assertFalse(llm_endpoint_allowed(url, False))
        for url in (
            "http://example.invalid",
            "https://example.invalid?q=x",
            "https://user:secret@example.invalid",
            "https://[::1",
            "https://localhost:99999",
        ):
            self.assertFalse(llm_endpoint_allowed(url, True))
        self.assertTrue(llm_endpoint_allowed("https://example.invalid", True))
        editor = OllamaPostEditor(Mock())
        with patch("urllib.request.build_opener", side_effect=AssertionError):
            self.assertEqual(
                editor._request(
                    "private", settings.Settings(llm_base_url="https://example.invalid")
                ),
                "",
            )

    @patch("codex_dictation_app_runtime.append_history")
    def test_review_never_runs_voice_commands_or_emits(self, store):
        runtime = _RuntimeHarness([])
        runtime.s = settings.Settings()
        runtime.handle_voice_command = Mock(side_effect=AssertionError)
        runtime.is_voice_command_text = Mock(side_effect=AssertionError)
        runtime.res_q.put(
            (
                "done",
                {
                    "text": "보내",
                    "source": "manual",
                    "elapsed": 0.25,
                    "audio_seconds": 0.5,
                },
            )
        )
        runtime.poll()
        self.assertEqual(runtime.last, "보내")
        self.assertEqual(runtime.emitted, [])
        store.assert_not_called()

    @patch("codex_dictation_app_runtime.append_history")
    def test_review_captured_before_setting_changed(self, store):
        runtime = _RuntimeHarness([])
        runtime.res_q.put(
            (
                "done",
                {
                    "text": "이전 내용",
                    "source": "manual",
                    "elapsed": 0.25,
                    "audio_seconds": 0.5,
                    "review_only": True,
                    "history_enabled": False,
                },
            )
        )
        runtime.poll()
        self.assertEqual(runtime.emitted, [])
        store.assert_not_called()

    def test_single_delete_and_clear_no_reimport(self):
        self.history.write_text(
            '{"text":"a","id":"1"}\ntruncated\n[]\n{"text":"b","id":"2"}\n',
            encoding="utf-8",
        )
        entries = read_history_entries(self.history, limit=1)
        self.assertEqual(entries[0]["text"], "b")
        self.assertTrue(remove_history(entries[0], self.history))
        self.assertEqual([r["text"] for r in read_history_entries(self.history)], ["a"])
        self.assertIn("truncated", self.history.read_text())
        self.assertTrue(remove_history(None, self.history))
        self.assertEqual(self.history.read_bytes(), b"")

    def test_summary_excludes_untrusted_values_even_in_legacy_logs(self):
        secret = "Private Name 123"
        log = self.root / "old.log"
        log.write_text(
            "Transcript ready " + secret + "\nerror: " + secret, encoding="utf-8"
        )
        s = settings.Settings(
            input_device=secret,
            llm_base_url=secret,
            initial_prompt=secret,
            whisper_model=secret,
            audio_profiles={secret: {}},
        )
        args = {
            "doctor_report": "Input devices: 3\nForeground window: "
            + secret
            + "\nkeyboard: missing "
            + secret,
            "log_path": log,
            "bundle_root": self.root,
            "now": datetime(2026, 1, 2, 3, 4, 5),
        }
        first = create_diagnostic_bundle(s, **args)
        second = create_diagnostic_bundle(s, **args)
        self.assertNotEqual(first, second)
        with zipfile.ZipFile(second) as bundle:
            for name in bundle.namelist():
                self.assertNotIn(secret.encode(), bundle.read(name))
            self.assertIn(b"Input devices: 3", bundle.read("doctor.txt"))
            self.assertIn(b"keyboard: unavailable", bundle.read("doctor.txt"))

    def test_jsonl_masked_and_invalid_tail_omitted(self):
        self.history.write_text(
            '{"text":"private-one","raw_text":"private-two","nested":{"api_key":"private-key"}}\n{"text":"private-truncated\n',
            encoding="utf-8",
        )
        target = export_share_safe_file(self.history)
        data = target.read_text("utf-8")
        self.assertNotIn("private", data)
        self.assertEqual(len([json.loads(line) for line in data.splitlines()]), 2)
        with self.assertRaises(ValueError):
            export_share_safe_file(self.history, self.history)
        with self.assertRaises(FileExistsError):
            export_share_safe_file(self.history, target)

    def test_private_paths_and_urls(self):
        value = mask_share_safe_text(
            r'path="C:\Users\Sample Person\Desktop\test.txt" /home/AnotherUser/x Authorization: Bearer abc123 https://example.invalid/private'
        )
        for token in (
            "Sample Person",
            "AnotherUser",
            "abc123",
            "example.invalid",
            "private",
        ):
            self.assertNotIn(token, value)
