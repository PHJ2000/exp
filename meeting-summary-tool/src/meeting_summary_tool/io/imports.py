"""텍스트, 자막, Voicepad 프로젝트를 공통 발언 목록으로 변환한다."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

from ..models import TranscriptDocument, TranscriptSegment

TEXT_TYPES = {".txt", ".md", ".srt", ".vtt", ".json"}
AUDIO_TYPES = {
    ".m4a",
    ".mp3",
    ".wav",
    ".flac",
    ".ogg",
    ".opus",
    ".aac",
    ".mp4",
    ".mov",
    ".webm",
}
MAX_TEXT = 2 * 1024 * 1024
MAX_ROWS = 10_000
MAX_LINE = 12_000
STAMP = r"(?:[0-9]{1,2}:)?[0-5][0-9]:[0-5][0-9](?:[.,][0-9]{1,3})?"
TIME_LINE = re.compile(rf"^({STAMP})[ \t]+-->[ \t]+({STAMP})(?:[ \t]+.*)?$")
PREFIX = re.compile(rf"^(?:\[({STAMP})\]|({STAMP})(?=\s))\s*")
PERSON = re.compile(
    r"^(?:\[([^\[\]]{1,48})\]|([\w가-힣. @-]{1,48})[:：](?!//))\s*(.+)$"
)
LABELS = frozenset(
    {
        "결정",
        "결정사항",
        "확정",
        "할 일",
        "액션",
        "조치",
        "담당",
        "기한",
        "메모",
        "안건",
        "요약",
        "task",
        "action",
        "decision",
        "todo",
        "deadline",
        "note",
    }
)


def seconds(stamp: str):
    parts = stamp.replace(",", ".").split(":")
    return (
        float(parts[-1])
        + 60 * int(parts[-2])
        + (3600 * int(parts[0]) if len(parts) == 3 else 0)
    )


def _speaker(line: str) -> tuple[str | None, str]:
    found = PERSON.match(line)
    if found:
        who = (found[1] or found[2]).strip()
        text = found[3].strip()
        if who and text and who.casefold() not in LABELS and not who.isdigit():
            return who, text
    return None, line


def _captions(body: str) -> list[TranscriptSegment]:
    result = []
    for block in re.split(r"\n[ \t]*\n", body):
        lines = block.strip().splitlines()
        if not lines or lines[0].startswith(("WEBVTT", "NOTE ", "STYLE", "REGION")):
            continue
        start = 0 if "-->" in lines[0] else 1
        if len(lines) <= start + 1 or not (
            match := TIME_LINE.fullmatch(lines[start].strip())
        ):
            raise ValueError("자막의 구간과 시간 표시를 확인해 주세요.")
        first, last = map(seconds, match.groups())
        if last <= first:
            raise ValueError("자막의 끝은 시작보다 늦어야 합니다.")
        text = " ".join(lines[start + 1 :]).strip()
        voice = re.match(r"^<v(?:\.[^ >]+)* ([^>]{1,48})>", text)
        text = html.unescape(
            re.sub(r"</?(?:v|i|u|b|c|ruby|rt|lang)(?:[ .][^>]*)?>", "", text)
        ).strip()
        name, spoken = (voice[1], text) if voice else _speaker(text)
        result.append(TranscriptSegment(spoken, name, first, last))
    return result


def _voicepad(body: str) -> list[TranscriptSegment]:
    try:
        payload = json.loads(body)
        if (
            not isinstance(payload, dict)
            or payload.get("schema") != "voicepad.captions/1"
        ):
            raise ValueError(
                "Voicepad 자막 JSON을 선택하세요. 회의첩 백업은 복원 메뉴에서 엽니다."
            )
        if not isinstance(payload["cues"], list):
            raise TypeError
        result = []
        last = 0
        for item in payload["cues"]:
            start, end = item["start_ms"], item["end_ms"]
            if (
                type(start) is not int
                or type(end) is not int
                or not last <= start < end < 360_000_000
                or not isinstance(item["text"], str)
            ):
                raise TypeError
            who, text = _speaker(" ".join(item["text"].splitlines()).strip())
            result.append(TranscriptSegment(text, who, start / 1000, end / 1000))
            last = end
        return result
    except (json.JSONDecodeError, KeyError, TypeError, RecursionError) as e:
        raise ValueError("Voicepad 자막의 시각이나 내용을 읽을 수 없습니다.") from e


def import_text(content: str, name: str = "회의.txt") -> TranscriptDocument:
    if not isinstance(content, str) or len(content.encode("utf-8")) > MAX_TEXT:
        raise ValueError("텍스트는 UTF-8 기준 2 MiB까지 읽을 수 있습니다.")
    body = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    if "\0" in body:
        raise ValueError("텍스트에 지원하지 않는 문자가 있습니다.")
    ext = Path(name).suffix.lower()
    if ext in (".srt", ".vtt"):
        rows = _captions(body)
    elif ext == ".json":
        rows = _voicepad(body)
    elif ext in (".txt", ".md"):
        rows = []
        for line in body.splitlines():
            line = line.strip()
            if not line:
                continue
            time = PREFIX.match(line)
            first = seconds(time[1] or time[2]) if time else None
            who, text = _speaker(line[time.end() :] if time else line)
            rows.append(TranscriptSegment(text, who, first))
    else:
        raise ValueError("TXT, MD, SRT, VTT, Voicepad JSON 파일을 지원합니다.")
    if not 1 <= len(rows) <= MAX_ROWS or any(
        not r.text.strip() or len(r.text) > MAX_LINE for r in rows
    ):
        raise ValueError(
            "발언은 1~10,000개로 나눠 주세요. 한 발언은 1~12,000자까지 쓸 수 있습니다."
        )
    return TranscriptDocument(
        source_file=Path(Path(name).name or "회의.txt"),
        segments=rows,
        full_text="\n".join(row.text for row in rows),
        duration_sec=max((row.end_sec or 0 for row in rows), default=0) or None,
        language="ko" if re.search("[가-힣]", body) else "en",
        model_name=ext[1:],
    )


def read_transcript(path: Path) -> TranscriptDocument:
    if path.stat().st_size > MAX_TEXT:
        raise ValueError("파일이 2 MiB를 초과합니다.")
    try:
        return import_text(path.read_text("utf-8-sig"), path.name)
    except UnicodeError as exc:
        raise ValueError("텍스트 파일을 UTF-8로 저장해 주세요.") from exc
