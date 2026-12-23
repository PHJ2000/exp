"""검토 가능한 회의록과 복원 가능한 JSON을 기록한다."""

from __future__ import annotations

import csv
import html
import io
import json
import os
import re
import tempfile
from datetime import date
from pathlib import Path

from ..config import resolve_default_output_dir
from ..evidence import inspect_record
from ..models import AudioInput, PipelineResult, SummaryDocument, TranscriptDocument
from ..records import clean_record, date_value, make_record


def slugify_title(raw_title: str):
    cleaned = re.sub(r"[^\w가-힣-]+", "-", raw_title.strip())[:52].strip("-")
    return cleaned or "meeting-summary"


def build_output_filename(audio_input: AudioInput):
    day = date_value(audio_input.meeting_date or date.today().isoformat())
    title = slugify_title(audio_input.meeting_title or audio_input.audio_path.stem)
    return f"{day}-{title}.md"


def resolve_output_path(audio_input: AudioInput):
    return (
        audio_input.output_dir or resolve_default_output_dir()
    ) / build_output_filename(audio_input)


def task_csv(rows):
    """할 일과 회의 식별에 필요한 값만 내보낸다. 수식으로 읽힐 수 있는 셀을 막는다."""
    def cell(value):
        if re.match(r"^[\s\ufeff\u200b]*[=+@＝＋＠－-]", value):
            return "'" + value
        return value

    out = io.StringIO(newline="")
    writer = csv.writer(out, quoting=csv.QUOTE_ALL)
    writer.writerow(["상태", "기한", "담당자", "할 일", "회의 날짜", "회의 제목", "회의 검토"])
    writer.writerows([cell(value) for value in row] for row in rows)
    return "\ufeff" + out.getvalue()


def _escape(value):
    text = html.escape(" ".join(value.split()), quote=False)
    return re.sub(r"([\\\[\]*_~`#|!])", r"\\\1", text)


def task_agenda(rows, today):
    """조회한 할 일에서 미완료 항목만 골라 다음 회의용으로 정리한다."""
    day = date_value(today)
    groups = {"기한 지남": [], "오늘 기한": [], "예정": [], "기한 미정": []}
    for status, due, owner, text, meeting_day, title, review in rows:
        if status != "미완료":
            continue
        if not due:
            group = "기한 미정"
        elif due < day:
            group = "기한 지남"
        else:
            group = "오늘 기한" if due == day else "예정"
        action = (
            f"- [ ] {_escape(text)}\n"
            f"  - 담당 {_escape(owner) if owner else '미정'} · 기한 {due or '미정'}\n"
            f"  - {_escape(title)} · {meeting_day} · {review}\n"
            "  - 논의 결과 및 다음 조치\n"
        )
        groups[group].append((due, action))

    count = sum(len(items) for items in groups.values())
    if not count:
        raise ValueError("조회한 할 일 중 미완료 항목이 없습니다.")
    lines = ["# 다음 회의 안건", "", f"{day} 기준 · 미완료 {count}건", ""]
    for heading, items in groups.items():
        if items:
            lines.extend([f"## {heading} · {len(items)}건", ""])
            lines.extend(action for _, action in sorted(items, key=lambda row: row[0]))
    return "\n".join(lines)


def _clock(seconds):
    if seconds is None:
        return ""
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02}:{m:02}:{s:02} "


def _yaml_value(value):
    return (
        json.dumps(value, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def markdown(record, *, include_transcript=True):
    r = clean_record(record)
    evidence = inspect_record(r)["groups"]

    def reference(group, index):
        evidence_row = evidence[group][index]
        ref = evidence_row["ref"]
        suffix = f" [발언 {ref}](#line-{ref})" if ref and include_transcript else ""
        if evidence_row["issues"]:
            suffix += " · 확인 필요 (" + ", ".join(evidence_row["issues"]) + ")"
        return suffix

    meta = {
        "title": r["title"],
        "date": r["date"],
        "attendees": r["attendees"],
        "language": r["language"],
        "status": "reviewed" if r["reviewed"] else "draft",
        "transcript_method": r["method"],
        "summary_method": r["provider"],
        "speaker_count": len({t["speaker"] for t in r["segments"] if t["speaker"]}),
    }
    lines = [
        "---",
        *[f"{k}: {_yaml_value(v)}" for k, v in meta.items()],
        "---",
        "",
        "# " + _escape(r["title"]),
        "",
        r["date"] + " · " + ("검토 완료" if r["reviewed"] else "검토 전 초안"),
        "",
        "참석자  " + _escape(", ".join(r["attendees"]) or "미입력"),
        "",
    ]
    if r["notes"]:
        lines.extend(
            ["## 메모", "", *[_escape(t) for t in r["notes"].splitlines()], ""]
        )
    lines.extend(
        [
            "## 요약",
            "",
            *(
                ["- " + _escape(t) + reference("summary", i)
                 for i, t in enumerate(line for line in r["summary"].splitlines() if line.strip())]
                or ["미입력"]
            ),
            "",
        ]
    )
    for key, label in (("decisions", "결정사항"), ("tasks", "액션 아이템")):
        lines.extend(["## " + label, ""])
        for i, item in enumerate(r[key]):
            line = "- "
            if key == "tasks":
                line += (
                    ("[x] " if item["done"] else "[ ] ")
                    + _escape(item["owner"] or "담당 미정")
                    + " · "
                    + (item["due"] or "기한 미정")
                    + " · "
                )
            line += _escape(item["text"])
            lines.append(line + reference(key, i))
        if not r[key]:
            lines.append("등록된 항목이 없습니다.")
        lines.append("")
    if include_transcript:
        lines.extend(["## 발언 원문", ""])
        for i, seg in enumerate(r["segments"], 1):
            lines.append(f'<a id="line-{i}"></a>')
            lines.append(
                f"**{i} · {_clock(seg['start'])}{_escape(seg['speaker'] or '화자 미지정')}**  "
            )
            lines.extend([_escape(seg["text"]), ""])
    return "\n".join(lines).rstrip() + "\n"


def render_markdown(
    audio_input: AudioInput,
    transcript: TranscriptDocument | None = None,
    summary: SummaryDocument | None = None,
):
    if not transcript or not transcript.has_content():
        raise ValueError("발언을 먼저 입력하세요.")
    return markdown(
        make_record(audio_input, transcript, summary or SummaryDocument(""))
    )


def write_unique(path: Path, body: str):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(prefix=".meeting-", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
            file.write(body)
            file.flush()
            os.fsync(file.fileno())
        for n in range(1, 1001):
            out = path if n == 1 else path.with_stem(f"{path.stem}-{n}")
            try:
                if os.name == "nt":
                    temp.rename(out)
                else:
                    os.link(temp, out)
                return out
            except FileExistsError:
                continue
        raise FileExistsError("같은 제목의 파일이 너무 많습니다.")
    finally:
        temp.unlink(missing_ok=True)


def write_markdown_output(result: PipelineResult):
    return write_unique(
        resolve_output_path(result.audio_input),
        render_markdown(result.audio_input, result.transcript, result.summary),
    )
