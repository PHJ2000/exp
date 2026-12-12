"""회의 한 건을 원자적으로 저장하고 이전 탭의 쓰기 요청을 거절한다."""

from __future__ import annotations

import json
import secrets
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .records import clean_record


class Conflict(ValueError):
    pass


class Missing(ValueError):
    pass


def _pack(doc):
    overview = {k: doc[k] for k in ("title", "date", "reviewed", "attendees")}
    overview["tasks"] = [{**item, "text": item["text"][:250]} for item in doc["tasks"]]
    return json.dumps(doc, ensure_ascii=False), json.dumps(overview, ensure_ascii=False)


def _stamp():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class Library:
    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = folder / "meetings.sqlite3"
        if self.path.is_symlink():
            raise ValueError("저장소 파일의 실제 위치를 선택하세요.")
        self.path.touch(mode=0o600, exist_ok=True)
        with self.session() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS records(
                id TEXT PRIMARY KEY,rev INTEGER NOT NULL DEFAULT 1,
                archived INTEGER NOT NULL DEFAULT 0,updated TEXT NOT NULL,
                data TEXT NOT NULL,overview TEXT NOT NULL)""")

    @contextmanager
    def session(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA secure_delete=ON")
            with db:
                yield db

    def list(self):
        with self.session() as db:
            return [
                {
                    "id": row["id"],
                    "rev": row["rev"],
                    "archived": bool(row["archived"]),
                    "updated": row["updated"],
                    **json.loads(row["overview"]),
                }
                for row in db.execute(
                    "SELECT id,rev,archived,updated,overview FROM records ORDER BY updated DESC, rowid DESC"
                )
            ]

    def read(self, uid):
        with self.session() as db:
            row = db.execute("SELECT * FROM records WHERE id=?", (uid,)).fetchone()
            if not row:
                raise Missing("이미 삭제된 회의입니다. 목록을 새로 고치세요.")
            return {
                "id": row["id"],
                "rev": row["rev"],
                "archived": bool(row["archived"]),
                "updated": row["updated"],
                "doc": json.loads(row["data"]),
            }

    def create(self, doc):
        uid = secrets.token_hex(16)
        data, overview = _pack(clean_record(doc))
        with self.session() as db:
            db.execute(
                "INSERT INTO records(id,updated,data,overview) VALUES(?,?,?,?)",
                (uid, _stamp(), data, overview),
            )
        return self.read(uid)

    def change(self, uid, rev, action, doc=None):
        if type(rev) is not int or not 1 <= rev < 2**63:
            raise ValueError("수정 번호가 올바르지 않습니다.")
        with self.session() as db:
            if action == "save":
                data, overview = _pack(clean_record(doc))
                op = db.execute(
                    """UPDATE records SET data=?,overview=?,updated=?,rev=rev+1
                               WHERE id=? AND rev=? AND archived=0""",
                    (data, overview, _stamp(), uid, rev),
                )
            elif action in ("archive", "restore"):
                archived = int(action == "archive")
                op = db.execute(
                    """UPDATE records SET archived=?,updated=?,rev=rev+1
                                WHERE id=? AND rev=? AND archived<>?""",
                    (archived, _stamp(), uid, rev, archived),
                )
            elif action == "delete":
                op = db.execute(
                    "DELETE FROM records WHERE id=? AND rev=? AND archived=1",
                    (uid, rev),
                )
            else:
                raise ValueError("알 수 없는 작업입니다.")
            if op.rowcount != 1:
                raise Conflict(
                    "다른 창에서 변경되었거나 보관된 회의입니다. 현재 편집본을 백업한 뒤 다시 여세요."
                )
            return {"id": uid, "rev": rev + 1}
