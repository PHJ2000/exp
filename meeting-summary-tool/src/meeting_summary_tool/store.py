"""회의 한 건을 원자적으로 저장하고 이전 탭의 쓰기 요청을 거절한다."""

from __future__ import annotations

import json
import re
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


def insert_record(db, doc, archived=False):
    """검사한 문서를 주어진 트랜잭션에 새 번호로 추가한다."""
    uid = secrets.token_hex(16)
    data, overview = _pack(doc)
    db.execute(
        "INSERT INTO records(id,updated,data,overview,archived) VALUES(?,?,?,?,?)",
        (uid, _stamp(), data, overview, int(archived)),
    )
    return uid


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

    def selected_tasks(self, refs):
        """목록과 같은 버전의 할 일을 한 번의 읽기 트랜잭션으로 가져온다."""
        if not isinstance(refs, list) or not 1 <= len(refs) <= 2000:
            raise ValueError("내보낼 할 일을 1~2,000개로 좁혀 주세요.")
        grouped = {}
        for pos, ref in enumerate(refs):
            if not isinstance(ref, dict) or not ref:
                raise ValueError("할 일 목록을 확인하세요.")
            uid, rev, index = (ref.get(k) for k in ("id", "rev", "index"))
            if not (
                isinstance(uid, str)
                and re.fullmatch("[a-f0-9]{32}", uid)
                and type(rev) is int and 1 <= rev < 2**63
                and type(index) is int and 0 <= index < 500
            ):
                raise ValueError("할 일의 회의 번호와 위치를 확인하세요.")
            entries = grouped.setdefault(uid, {})
            if index in entries:
                raise ValueError("목록에 같은 할 일이 두 번 들어 있습니다.")
            entries[index] = (pos, rev)

        # 목록용 미리보기는 250자로 잘린다. 회의마다 한 번만 원문을 읽고
        # 선택된 값만 보관한 뒤 화면에 표시된 순서대로 돌려준다.
        selected = [None] * len(refs)
        with self.session() as db:
            db.execute("BEGIN")
            for uid, entries in grouped.items():
                row = db.execute(
                    "SELECT rev,data FROM records WHERE id=? AND archived=0", (uid,)
                ).fetchone()
                if not row or any(row["rev"] != rev for _, rev in entries.values()):
                    raise Conflict("회의가 변경되었습니다. 새로 고침 후 다시 내보내세요.")
                doc = json.loads(row["data"])
                for index, (pos, _) in entries.items():
                    if index >= len(doc["tasks"]):
                        raise ValueError("목록에 없는 할 일입니다.")
                    task = doc["tasks"][index]
                    selected[pos] = (
                        "완료" if task["done"] else "미완료",
                        task["due"], task["owner"], task["text"],
                        doc["date"], doc["title"],
                        "검토 완료" if doc["reviewed"] else "검토 전",
                    )
        return selected

    def create(self, doc):
        with self.session() as db:
            uid = insert_record(db, clean_record(doc))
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
