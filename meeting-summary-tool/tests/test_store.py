import csv
import io
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from meeting_summary_tool.cli import build_parser
from meeting_summary_tool.server import Book
from meeting_summary_tool.store import Conflict, Library, Missing
from meeting_summary_tool.stt.transcribe import TranscriptionError
from tests.test_workflow import sample


class Persistence(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.lib = Library(self.root)

    def test_roundtrip_and_new_copy(self):
        record = self.lib.create(sample())
        another = self.lib.create(record["doc"])
        self.assertNotEqual(record["id"], another["id"])
        fresh = Library(self.root)
        self.assertEqual(len(fresh.list()), 2)
        self.assertEqual(fresh.read(record["id"]), record)
        self.assertNotIn("segments", fresh.list()[0])

    def test_stale_editor_loses_no_updates(self):
        item = self.lib.create(sample())
        barrier = threading.Barrier(2)

        def save(name):
            barrier.wait()
            try:
                self.lib.change(
                    item["id"], item["rev"], "save", {**item["doc"], "title": name}
                )
                return name
            except Conflict:
                return None

        with ThreadPoolExecutor(2) as pool:
            winner = [w for w in pool.map(save, ["A", "B"]) if w]
        final = self.lib.read(item["id"])
        self.assertEqual([final["doc"]["title"]], winner)
        self.assertEqual(final["rev"], 2)

    def test_archive_restore_then_delete(self):
        item = self.lib.create(sample())
        uid = item["id"]
        with self.assertRaises(Conflict):
            self.lib.change(uid, 1, "delete")
        self.lib.change(uid, 1, "archive")
        self.assertTrue(self.lib.read(uid)["archived"])
        with self.assertRaises(Conflict):
            self.lib.change(uid, 2, "save", sample())
        self.lib.change(uid, 2, "restore")
        self.assertFalse(self.lib.read(uid)["archived"])
        self.lib.change(uid, 3, "archive")
        self.lib.change(uid, 4, "delete")
        with self.assertRaises(Missing):
            self.lib.read(uid)

    def test_bad_update_does_not_damage_db(self):
        item = self.lib.create(sample())
        with self.assertRaises(ValueError):
            self.lib.change(item["id"], item["rev"], "save", {})
        self.assertEqual(item, self.lib.read(item["id"]))


class ServerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        args = build_parser().parse_args(
            ["--serve", "--workspace", folder.name, "--offline"]
        )
        self.server = Book(args)
        t = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.01},
            daemon=True,
        )
        t.start()
        self.addCleanup(t.join, 2)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.headers = {
            "Content-Type": "application/json",
            "X-Book-Key": self.server.token,
            "Origin": self.server.origin,
        }

    def call(self, params=None, *, headers=None, path="/api", body=None, method="POST"):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=4)
        self.addCleanup(connection.close)
        data = body if body is not None else json.dumps(params).encode()
        connection.request(
            method, path, data, headers={**self.headers, **(headers or {})}
        )
        reply = connection.getresponse()
        raw = reply.read()
        if reply.getheader("Content-Type", "").startswith("application/json"):
            raw = json.loads(raw)
        return reply.status, raw, reply.headers

    def test_full_backup_requires_session_and_preview(self):
        self.server.library.create(sample())
        status, raw, response = self.call({"action": "export_library"})
        self.assertEqual(status, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertNotIn(self.server.token.encode(), raw)
        headers = {"Content-Type": "application/octet-stream"}
        self.assertEqual(self.call(path="/collection", body=raw)[0], 415)
        for extra, expected in (
            ({"Origin": "null"}, 403),
            ({"X-Book-Key": ""}, 403),
            ({"X-Book-Review": "unknown"}, 409),
            ({}, 200),
        ):
            status, _, _ = self.call(
                path="/collection", body=raw, headers={**headers, **extra}
            )
            self.assertEqual(status, expected)
        self.assertEqual(len(self.server.library.list()), 1)

    def test_static_py_resources(self):
        for asset in [
            "/", "/app.js", "/style.css", "/icon.svg",
            "/transfer.js", "/library.js", "/ui.js", "/api.js", "/draft.js", "/recording.js", "/evidence.js",
        ]:
            status, body, headers = self.call(method="GET", path=asset)
            self.assertEqual(status, 200)
            self.assertNotIn(self.server.token.encode(), body)
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
            self.assertEqual(headers["Cache-Control"], "no-store")

    def test_requests_require_current_session(self):
        for extra in (
            {"Host": "elsewhere.invalid"},
            {"Origin": "https://example.invalid"},
            {"Origin": "null"},
            {"X-Book-Key": ""},
        ):
            self.assertEqual(self.call({"action": "list"}, headers=extra)[0], 403)
        self.assertEqual(self.call(method="GET", path="/meetings.sqlite3")[0], 404)

    def test_validation(self):
        self.assertEqual(self.call(body=b"{bad")[0], 400)
        self.assertEqual(self.call({"action": "import", "doc": {}})[0], 400)
        self.assertEqual(
            self.call({"action": "list"}, headers={"Content-Type": "text/plain"})[0],
            415,
        )
        self.assertEqual(
            self.call(headers={"Content-Length": str(20 * 1024**2)})[0], 413
        )
        self.assertEqual(self.call({"action": "read", "id": "z" * 32})[0], 400)

    def test_filtered_tasks_use_full_text_order_and_omit_other_data(self):
        def create(title, owner):
            doc = sample()
            doc["title"] = title
            doc["tasks"][0].update(owner=owner, text="+계획 " + "가" * 400 + " 끝")
            doc["tasks"][1].update(done=True, due="")
            doc["notes"] = "비공개 메모"
            doc["segments"][0]["text"] = "비공개 녹취"
            return self.call({"action": "import", "doc": doc})[1]

        a = create("=1", "@기획")
        b = create('후속, "공개"', "-운영")
        entries = [
            {"id": r["id"], "rev": r["rev"], "index": index}
            for r, index in [(a, 1), (b, 0), (a, 0)]
        ]
        payload = {"action": "task_csv", "rows": entries}
        status, result, _ = self.call(payload)
        self.assertEqual(status, 200)
        self.assertTrue(result["file"].startswith("\ufeff"))
        self.assertNotIn("비공개", result["file"])
        rows = list(csv.reader(io.StringIO(result["file"][1:])))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1][0:2], ["완료", ""])
        self.assertEqual(rows[2][5], b["doc"]["title"])
        self.assertEqual(rows[2][2], "'-운영")
        self.assertEqual(rows[3][5], "'=1")
        self.assertEqual(rows[3][2], "'@기획")
        self.assertEqual(rows[3][3], "'" + a["doc"]["tasks"][0]["text"])
        self.assertEqual(self.call({"action": "save", **a})[0], 200)
        status, result, _ = self.call(payload)
        self.assertEqual(status, 409)
        self.assertNotIn("file", result)

    def agenda_case(self):
        doc = sample()
        doc.update(notes="개인 메모", title="기획 #1", attendees=["별도 참석자"])
        doc["segments"][0]["text"] = "개인 발언"
        doc["tasks"] = [
            {**doc["tasks"][0], "text": name, "owner": owner, "due": due, "done": done}
            for name, owner, due, done in [
                ("다음 일정", "소라", "2027-01-03", False),
                ("처리함", "비공개", "2026-12-24", True),
                ("미지정", "", "", False),
                ("이전 일정", "기획팀", "2026-12-12", False),
                ("<확인> " + "나" * 400 + " 끝", "영희", "2026-12-24", False),
                ("먼저 논의", "[팀장]", "2027-01-01", False),
            ]
        ]
        record = self.call({"action": "import", "doc": doc})[1]
        rows = [
            {"id": record["id"], "rev": record["rev"], "index": i}
            for i in range(6)
        ]
        return record, {"action": "task_agenda", "rows": rows, "today": "2026-12-24"}

    def test_agenda_groups_open_tasks_without_private_notes_or_completed_rows(self):
        record, request = self.agenda_case()
        status, response, _ = self.call(request)
        self.assertEqual(status, 200)
        body = response["file"]
        self.assertEqual(body.count("- [ ]"), 5)
        self.assertIn("미완료 5건", body)
        self.assertIn("담당 미정 · 기한 미정", body)
        self.assertIn("&lt;확인&gt; " + "나" * 400 + " 끝", body)
        self.assertIn(r"기획 \#1", body)
        self.assertIn(r"\[팀장\]", body)
        self.assertIn("## 예정 · 2건", body)
        order = ["이전 일정", "오늘 기한", "먼저 논의", "다음 일정", "미지정"]
        self.assertEqual(sorted(order, key=body.index), order)
        for secret in ("개인 발언", "개인 메모", "별도 참석자", "처리함", "비공개", record["id"]):
            self.assertNotIn(secret, body)
        self.assertEqual(self.call({"action": "read", "id": record["id"]})[1], record)

    def test_agenda_rejects_stale_preview_and_archived_meetings(self):
        for action in ("archive", "save"):
            record, request = self.agenda_case()
            self.assertEqual(self.call(request)[0], 200)
            record["doc"]["tasks"][0]["done"] = True
            self.assertEqual(self.call({"action": action, **record})[0], 200)
            status, result, _ = self.call(request)
            self.assertEqual(status, 409)
            self.assertNotIn("file", result)

    def test_agenda_rejects_impossible_day_empty_and_duplicate_selections(self):
        _, request = self.agenda_case()
        rows = request["rows"]
        for change in (
            {"rows": [rows[1]]}, {"rows": []}, {"rows": rows * 2},
            {"today": "2026-02-29"}, {"today": None},
        ):
            status, result, _ = self.call({**request, **change})
            self.assertEqual(status, 400)
            self.assertNotIn("file", result)

    def test_task_export_rejects_outdated_or_malformed_rows(self):
        doc = self.call({"action": "import", "doc": sample()})[1]
        item = {"id": doc["id"], "rev": doc["rev"], "index": 0}
        for bad in (
            None, [], {}, [1], [{}], [item] * 2001, [item, item],
            [{**item, "index": -1}], [{**item, "index": 4}],
            [{**item, "index": True}], [{**item, "rev": True}],
            [{**item, "rev": 2**64}], [{**item, "id": []}],
        ):
            self.assertEqual(self.call({"action": "task_csv", "rows": bad})[0], 400)
        self.assertEqual(self.call({"action": "archive", **doc})[0], 200)
        payload = {"action": "task_csv", "rows": [{**item, "rev": 2}]}
        self.assertEqual(self.call(payload)[0], 409)

    def test_workflow(self):
        status, item, _ = self.call(
            {
                "action": "create",
                "title": "이번 회의",
                "date": "2026-05-10",
                "body": "하영: 내일 확인할게요.",
            }
        )
        self.assertEqual(status, 200)
        self.assertEqual(item["doc"]["tasks"][0]["due"], "2026-05-11")
        self.assertEqual(self.call({"action": "save", **item})[0], 200)
        self.assertEqual(self.call({"action": "save", **item})[0], 409)
        self.assertEqual(self.call({"action": "list"})[1]["items"][0]["rev"], 2)
        self.assertIn(
            "발언 원문",
            self.call({"action": "markdown", "doc": item["doc"], "full": True})[1][
                "file"
            ],
        )
        self.assertNotIn(
            "발언 원문",
            self.call({"action": "markdown", "doc": item["doc"]})[1]["file"],
        )

    def test_audio_cleanup_on_failure(self):
        paths = []

        def fake(path, **kwargs):
            paths.append(path)
            self.assertEqual(path.read_bytes(), b"sample")
            self.assertTrue(kwargs["offline"])
            raise TranscriptionError("test failure")

        with patch("meeting_summary_tool.server.transcribe_audio", side_effect=fake):
            status, _, _ = self.call(
                path="/audio",
                body=b"sample",
                headers={
                    "X-Media-Suffix": ".wav",
                    "X-Metadata": '{"title":"test","date":"2026-01-01"}',
                },
            )
            self.assertEqual(status, 422)
        self.assertFalse(paths[0].exists())
        self.assertFalse(paths[0].parent.exists())
        self.assertFalse(self.server.audio.locked())
        self.assertEqual(self.server.library.list(), [])
