"""브라우저, CLI, 백업이 공유하는 데이터 계약. 원본 경로와 녹음은 제외한다."""

from __future__ import annotations

import json
import math
import re
from datetime import date
from pathlib import Path

from .io.imports import MAX_LINE, MAX_ROWS
from .models import AudioInput, SummaryDocument, TranscriptDocument, TranscriptSegment
from .summarize.backend import SummaryRequest, build_default_backend

SCHEMA = "meeting-book/1"
MAX_RECORD = 6 * 1024 * 1024


def text(value, maximum=120, *, required=False, multiline=False):
    if (
        not isinstance(value, str)
        or len(value) > maximum
        or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", value)
    ):
        raise ValueError(f"입력 내용의 형식을 확인하세요. 최대 {maximum:,}자입니다.")
    if required and not value.strip():
        raise ValueError("빈 항목에는 내용을 입력하거나 해당 항목을 삭제하세요.")
    return value.strip() if multiline else " ".join(value.split())


def date_value(raw: str, *, optional=False):
    if raw == "" and optional:
        return ""
    if not isinstance(raw, str) or not re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", raw):
        raise ValueError("날짜는 YYYY-MM-DD 형식이어야 합니다.")
    try:
        date.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError("달력에서 유효한 날짜를 선택하세요.") from exc
    return raw


def _list(value, max_size=500):
    if not isinstance(value, list) or len(value) > max_size:
        raise ValueError(f"목록에 최대 {max_size:,}개까지 저장할 수 있습니다.")
    return value


def _bool(value):
    if type(value) is not bool:
        raise ValueError("확인 상태가 올바르지 않습니다.")
    return value


def _clock(value):
    if value is None:
        return None
    if (
        type(value) not in (int, float)
        or not 0 <= value <= 360000
        or not math.isfinite(value)
    ):
        raise ValueError("발언 시각이 올바르지 않습니다.")
    return round(value, 3)


def _obj(value):
    if not isinstance(value, dict):
        raise ValueError("항목 형식을 확인하세요.")
    return value


def clean_segments(raw):
    rows = []
    for row in _list(raw, MAX_ROWS):
        row = _obj(row)
        start, end = _clock(row.get("start")), _clock(row.get("end"))
        if end is not None and (start is None or end < start):
            raise ValueError("발언 종료 시각을 확인하세요.")
        rows.append(
            {
                "start": start,
                "end": end,
                "speaker": text(row.get("speaker", ""), 80),
                "text": text(row.get("text"), MAX_LINE, required=True, multiline=True),
            }
        )
    if not rows:
        raise ValueError("발언 원문을 넣어 주세요.")
    return rows


def clean_record(data):
    data = _obj(data)
    if data.get("schema") != SCHEMA:
        raise ValueError("회의첩 백업 형식을 확인하세요.")
    rows = clean_segments(data.get("segments"))
    result = {
        "schema": SCHEMA,
        "title": text(data.get("title"), 160, required=True),
        "date": date_value(data.get("date")),
        "attendees": list(
            dict.fromkeys(
                text(name, 80, required=True)
                for name in _list(data.get("attendees"), 200)
            )
        ),
        "notes": text(data.get("notes", ""), 12000, multiline=True),
        "summary": text(data.get("summary"), 20000, multiline=True),
        "segments": rows,
        "reviewed": _bool(data.get("reviewed", False)),
        "language": text(data.get("language", "ko"), 20),
        "provider": text(data.get("provider", "local"), 40),
        "method": text(data.get("method", "txt"), 64),
        "warnings": [text(t, 300) for t in _list(data.get("warnings", []), 10)],
    }
    for group in ("decisions", "tasks"):
        result[group] = []
        for item in _list(data.get(group)):
            item = _obj(item)
            ref = item.get("source")
            if ref is not None and (type(ref) is not int or not 1 <= ref <= len(rows)):
                raise ValueError("항목의 근거 발언 번호가 범위를 벗어났습니다.")
            cleaned = {
                "text": text(item.get("text"), MAX_LINE, required=True),
                "source": ref,
            }
            if group == "tasks":
                cleaned.update(
                    owner=text(item.get("owner", ""), 80),
                    due=date_value(item.get("due", ""), optional=True),
                    done=_bool(item.get("done", False)),
                )
            result[group].append(cleaned)
    if len(json.dumps(result, ensure_ascii=False).encode()) > MAX_RECORD:
        raise ValueError("회의 한 건의 용량은 최대 6 MiB입니다.")
    return result


def make_record(
    audio: AudioInput, transcript: TranscriptDocument, summary: SummaryDocument
):
    return clean_record(
        dict(
            schema=SCHEMA,
            title=audio.meeting_title or audio.audio_path.stem,
            date=audio.meeting_date or date.today().isoformat(),
            attendees=audio.attendees
            or list(dict.fromkeys(s.speaker for s in transcript.segments if s.speaker))[
                :200
            ],
            notes=audio.notes or "",
            summary=summary.summary,
            segments=[
                dict(
                    text=s.text,
                    speaker=s.speaker or "",
                    start=s.start_sec,
                    end=s.end_sec,
                )
                for s in transcript.segments
            ]
            or [dict(text=s) for s in transcript.iter_lines()],
            decisions=[dict(text=d.text, source=d.source) for d in summary.decisions],
            tasks=[
                dict(
                    text=a.text,
                    source=a.source,
                    done=a.done,
                    owner=a.owner or "",
                    due=a.due_date or "",
                )
                for a in summary.action_items
            ],
            language=transcript.language,
            method=transcript.model_name or "",
            provider=summary.provider or "local",
            warnings=(transcript.warnings + summary.warnings)[:10],
        )
    )


def extract(audio: AudioInput, doc: TranscriptDocument, *, ollama=None):
    request = SummaryRequest(
        doc,
        job_id="local",
        meeting_title=audio.meeting_title,
        meeting_date=audio.meeting_date,
        model_provider="ollama" if ollama else "local",
        model_name=ollama,
    )
    result = build_default_backend().summarize(request)
    return make_record(
        audio,
        doc,
        SummaryDocument(
            result.summary,
            result.decisions,
            result.action_items,
            result.provider,
            result.model_name,
            result.warnings,
        ),
    )


def regenerate(data, *, ollama=None):
    record = clean_record(data)
    doc = TranscriptDocument(
        Path("local.txt"), language=record["language"], model_name=record["method"]
    )
    doc.segments = [
        TranscriptSegment(t["text"], t["speaker"], t["start"], t["end"])
        for t in record["segments"]
    ]
    return extract(
        AudioInput(
            doc.source_file,
            record["title"],
            record["date"],
            record["attendees"],
            record["notes"],
        ),
        doc,
        ollama=ollama,
    )
