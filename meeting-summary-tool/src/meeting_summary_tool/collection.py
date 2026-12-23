"""여러 회의의 평문 백업과 추가 전용 복원. 녹음, 수정 번호와 기기 식별자는 제외한다."""

from __future__ import annotations

import hashlib
import io
import json
from collections import Counter

from .records import MAX_RECORD, clean_record
from .store import Conflict, insert_record

SCHEMA = "meeting-book/library/1"
LIMIT = 64 * 1024 * 1024
COUNT = 1000


def _line(archived, data):
    flag = b"true" if archived else b"false"
    return b'{"archived":' + flag + b',"doc":' + data.encode() + b"}\n"


def export_library(library):
    rows = bytearray()
    count = 0
    # 한 쿼리의 일관된 결과를 오래된 순서로 보낸다. 복원한 순서도 동일하다.
    with library.session() as db:
        for row in db.execute(
            "SELECT archived,data FROM records ORDER BY updated,rowid"
        ):
            count += 1
            rows.extend(_line(row["archived"], row["data"]))
            if count > COUNT or len(rows) > LIMIT:
                raise ValueError("전체 백업은 회의 1,000건, 64 MiB까지 가능합니다.")
    if not count:
        raise ValueError("저장된 회의가 없습니다. 목록을 새로 고치세요.")
    header = (
        json.dumps(
            {
                "schema": SCHEMA,
                "count": count,
                "sha256": hashlib.sha256(rows).hexdigest(),
            }
        ).encode()
        + b"\n"
    )
    if len(header) + len(rows) > LIMIT:
        raise ValueError("전체 백업은 64 MiB까지 가능합니다.")
    return header + rows


def _open(raw):
    if not 0 < len(raw) <= LIMIT:
        raise ValueError("64 MiB 이내의 전체 백업 파일을 선택하세요.")
    stream = io.BytesIO(raw)
    header = json.loads(stream.readline(256))
    if (
        not isinstance(header, dict)
        or header.get("schema") != SCHEMA
        or type(header.get("count")) is not int
        or not 1 <= header["count"] <= COUNT
        or hashlib.sha256(memoryview(raw)[stream.tell() :]).hexdigest()
        != header.get("sha256")
    ):
        raise ValueError(
            "전체 백업의 형식 또는 검사값이 맞지 않습니다. 원본 파일을 확인하세요."
        )
    return stream, header["count"]


def _entries(stream, size):
    for _ in range(size):
        line = stream.readline(MAX_RECORD + 128)
        if not line.endswith(b"\n"):
            raise ValueError("회의 본문의 크기 또는 백업 건수를 확인하세요.")
        item = json.loads(line)
        if not isinstance(item, dict) or type(item.get("archived")) is not bool:
            raise ValueError("백업한 회의의 보관 상태를 확인하세요.")
        doc = clean_record(item.get("doc"))
        if doc != item["doc"]:
            raise ValueError("누락되었거나 지원하지 않는 회의 항목이 있습니다.")
        yield item["archived"], doc
    if stream.read(1):
        raise ValueError("백업 건수가 맞지 않습니다.")


def _key(archived, doc):
    # 자막의 1.0초는 브라우저를 거치면 1초로 저장될 수 있다.
    # 대조할 때만 밀리초로 맞춘다. 원래 표현과 백업 파일은 유지한다.
    def millis(value):
        return None if value is None else round(value * 1000)

    doc = {
        **doc,
        "segments": [
            {**s, "start": millis(s["start"]), "end": millis(s["end"])}
            for s in doc["segments"]
        ],
    }
    return hashlib.sha256(
        _line(archived, json.dumps(doc, sort_keys=True, ensure_ascii=False))
    ).digest()


def restore_library(library, raw, review=None):
    """미리보기 때의 파일과 DB에서만 확정한다. 같은 회의가 두 건이면 두 건을 보존한다."""
    stream, size = _open(raw)
    applying = review is not None
    rows = []
    known = Counter()
    names = set()
    state = hashlib.sha256(raw)
    with library.session() as db:
        db.execute("BEGIN IMMEDIATE" if applying else "BEGIN")
        for row in db.execute("SELECT id,rev,archived,data FROM records ORDER BY id"):
            state.update(f"{row['id']}:{row['rev']}\n".encode())
            doc = json.loads(row["data"])
            names.add((doc["title"], doc["date"]))
            known[_key(row["archived"], doc)] += 1
        if applying and state.hexdigest() != review:
            raise Conflict(
                "회의 목록 또는 파일이 바뀌었습니다. 닫고 백업 파일을 다시 선택하세요."
            )
        for archived, doc in _entries(stream, size):
            key = _key(archived, doc)
            title, day = doc["title"], doc["date"]
            exists = known[key] > 0
            if exists:
                known[key] -= 1
            elif applying:
                insert_record(db, doc, archived)
            rows.append(
                {
                    "title": title,
                    "date": day,
                    "archived": archived,
                    "duplicate": exists,
                    "similar": not exists and (title, day) in names,
                }
            )
    return {"review": state.hexdigest(), "rows": rows}
