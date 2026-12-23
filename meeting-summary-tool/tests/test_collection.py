"""회의 전체 백업 간 이동, 충돌, 중복과 원자성."""

import hashlib
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from meeting_summary_tool.collection import SCHEMA, export_library, restore_library
from meeting_summary_tool.store import Conflict, Library
from tests.test_workflow import sample


def series(*objects):
    payload = b"".join(json.dumps(r).encode() + b"\n" for r in objects)
    header = {
        "schema": SCHEMA,
        "count": len(objects),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }
    return json.dumps(header).encode() + b"\n" + payload


class Collection(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.src = Library(Path(folder.name) / "before")
        self.dst = Library(Path(folder.name) / "after")
        doc = sample()
        doc["reviewed"] = True
        doc["tasks"][0]["done"] = True
        doc["notes"] = "첫 줄\n두 번째 줄🙂\u2028목록"
        self.first = self.src.create(doc)
        self.src.create(doc)
        old = self.src.create({**doc, "title": "예전 회의"})
        self.src.change(old["id"], 1, "archive")
        self.raw = export_library(self.src)

    def test_preview_appending_and_second_restore(self):
        current = self.dst.create(self.first["doc"])
        self.assertNotIn(self.first["id"].encode(), self.raw)
        preview = restore_library(self.dst, self.raw)
        self.assertEqual(
            [r["duplicate"] for r in preview["rows"]], [True, False, False]
        )
        self.assertEqual(len(self.dst.list()), 1)
        restore_library(self.dst, self.raw, preview["review"])
        self.assertEqual(self.dst.read(current["id"]), current)
        self.assertEqual(export_library(self.dst), self.raw)
        review = restore_library(self.dst, self.raw)
        self.assertTrue(all(r["duplicate"] for r in review["rows"]))
        restore_library(self.dst, self.raw, review["review"])
        self.assertEqual(len(self.dst.list()), 3)

    def test_equivalent_timestamp_formats(self):
        doc = sample()
        doc["segments"][0].update(start=1.0, end=2.0)
        self.dst.create(doc)
        doc["segments"][0].update(start=1, end=2)
        incoming = series({"archived": False, "doc": doc})
        self.assertTrue(restore_library(self.dst, incoming)["rows"][0]["duplicate"])
        doc["segments"][0].update(start=1.001)
        incoming = series({"archived": False, "doc": doc})
        self.assertFalse(restore_library(self.dst, incoming)["rows"][0]["duplicate"])

    def test_same_name_and_date_different_contents_never_replaces(self):
        current = self.dst.create({**self.first["doc"], "notes": "뒤에 수정함"})
        preview = restore_library(self.dst, self.raw)
        self.assertTrue(preview["rows"][0]["similar"])
        restore_library(self.dst, self.raw, preview["review"])
        self.assertEqual(self.dst.read(current["id"]), current)
        self.assertEqual(len(self.dst.list()), 4)

    def test_conflict_on_changed_file_or_new_revision_or_deleted_meeting(self):
        current = self.dst.create(self.first["doc"])
        preview = restore_library(self.dst, self.raw)
        different = export_library(self.dst)
        with self.assertRaises(Conflict):
            restore_library(self.dst, different, preview["review"])
        self.dst.change(current["id"], 1, "archive")
        with self.assertRaises(Conflict):
            restore_library(self.dst, self.raw, preview["review"])
        review = restore_library(self.dst, self.raw)
        self.assertFalse(review["rows"][0]["duplicate"])
        self.dst.change(current["id"], 2, "delete")
        with self.assertRaises(Conflict):
            restore_library(self.dst, self.raw, review["review"])
        self.assertEqual(self.dst.list(), [])

    def test_missing_lines_changed_bytes_and_invalid_documents(self):
        row = {"archived": False, "doc": self.first["doc"]}
        for broken in (
            b"",
            self.raw[:-1],
            self.raw + b"{}\n",
            self.raw.replace(b"true", b"0", 1),
            self.raw.replace(b'"count": 3', b'"count": 1'),
            series(row, {**row, "archived": 1}),
            series(row, {"archived": True, "doc": {**row["doc"], "segments": []}}),
            series(row, {"archived": True, "doc": {**row["doc"], "new": "정보"}}),
        ):
            with self.assertRaises(ValueError):
                restore_library(self.dst, broken)
            self.assertEqual(self.dst.list(), [])

    def test_rollback_after_second_insert_is_refused(self):
        with self.dst.session() as db:
            db.execute("""CREATE TRIGGER fail BEFORE INSERT ON records
                WHEN (SELECT COUNT(*) FROM records)>0
                BEGIN SELECT RAISE(ABORT,'시험 중단'); END;""")
        preview = restore_library(self.dst, self.raw)
        with self.assertRaises(sqlite3.IntegrityError):
            restore_library(self.dst, self.raw, preview["review"])
        self.assertEqual(self.dst.list(), [])

    def test_concurrent_confirmation_only_one_commit(self):
        token = restore_library(self.dst, self.raw)["review"]

        def attempt(_):
            try:
                restore_library(self.dst, self.raw, token)
                return True
            except Conflict:
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(attempt, range(2))), 1)
        self.assertEqual(export_library(self.dst), self.raw)

    def test_limit_never_exports_partial_data(self):
        with self.assertRaises(ValueError):
            export_library(self.dst)
        for setting in ({"COUNT": 2}, {"LIMIT": len(self.raw) - 1}):
            with patch.multiple("meeting_summary_tool.collection", **setting):
                with self.assertRaises(ValueError):
                    export_library(self.src)
                with self.assertRaises(ValueError):
                    restore_library(self.dst, self.raw)
