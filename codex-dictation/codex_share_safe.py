from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent
TEXT_KEYS_TO_MASK = {
    "text",
    "input_text",
    "output_text",
    "selection_text",
    "source_text",
    "prompt",
    "raw_text",
    "transcript",
    "initial_prompt",
    "corrected_text",
    "window_title",
    "title",
    "subtitle",
    "content",
    "input_device",
    "selected_audio_profile",
    "llm_model",
}
WINDOWS_PATH_PATTERN = re.compile(
    r"(?P<path>(?<![A-Za-z])(?:[A-Za-z]:[\\/]|\\\\)[^\s\"'<>|]+)"
)
POSIX_PATH_PATTERN = re.compile(
    r"(?<![\w:<>/.-])(?P<path>/(?:home|Users|opt|var|tmp|srv)/[^\s\"'<>|]+)"
)
QUOTED_PATH = re.compile(
    r"""(?P<quote>["'])(?P<path>(?:[A-Za-z]:[\\/]|\\\\|/(?:home|Users|var|tmp)/)[^"'\r\n]+)(?P=quote)"""
)
PRIVATE_FIELD = re.compile(
    r"(?:^|[_-])(?:secret|password|passwd|authorization|cookie|key|token|webhook|credential)(?:$|[_-])",
    re.IGNORECASE,
)
SECRET_IN_TEXT = re.compile(
    r"(?i)(\b(?:api[_-]?key|password|token|secret|authorization)\s*[:=]\s*)(?:bearer\s+)?(?:\S+)"
)
REMOTE_URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
LOCAL_HOST_URL_PATTERN = re.compile(
    r"(?P<scheme>https?://)(?P<host>localhost|127\.0\.0\.1)(?P<port>:\d+)?",
    re.IGNORECASE,
)
LOCAL_HOST_PATTERN = re.compile(
    r"(?<![\w.-])(?P<host>localhost|127\.0\.0\.1)(?P<port>:\d+)?(?![\w.-])",
    re.IGNORECASE,
)
GENERIC_USER_HOME_PATTERN = re.compile(
    r"(?i)^(?P<drive>[A-Z]:)[/\\]Users[/\\](?P<username>[^/\\]+)(?P<rest>(?:[/\\].*)?)$"
)
USER_ASSIGNMENT_PATTERN = re.compile(
    r"(?P<prefix>\b(?:user(?:name)?|owner|account)\b\s*[:=]\s*[\"']?)(?P<value>[A-Za-z0-9._-]+)(?P<suffix>[\"']?)",
    re.IGNORECASE,
)


def _normalize_slashes(value: str) -> str:
    return value.replace("\\", "/")


def _masked_text(text: str) -> str:
    return f"<masked-text:{len(text)} chars>"


def _known_usernames(home: Path | None = None) -> set[str]:
    candidates = {
        (home or Path.home()).name,
        os.environ.get("USERNAME", ""),
        PureWindowsPath(os.environ.get("USERPROFILE", "")).name,
        os.environ.get("USER", ""),
    }
    return {value.casefold() for value in candidates if value}


def _mask_known_usernames(text: str, *, home: Path | None = None) -> str:
    masked = text
    for username in sorted(_known_usernames(home), key=len, reverse=True):
        pattern = re.compile(
            rf"(?<![\w.-]){re.escape(username)}(?![\w.-])", re.IGNORECASE
        )
        masked = pattern.sub("<user-name>", masked)
    return masked


def _sanitize_path(
    path_text: str, *, project_root: Path | None = None, home: Path | None = None
) -> str:
    # Lexical operations only. A log may contain paths from another OS.
    parser = PureWindowsPath if PureWindowsPath(path_text).drive else PurePosixPath
    candidate = parser(path_text)
    for path, marker in [
        (project_root or PROJECT_ROOT, ""),
        (home or Path.home(), "<user-home>"),
    ]:
        base = parser(str(path))
        if not base.is_absolute() or not candidate.is_relative_to(base):
            continue
        relative = candidate.relative_to(base)
        if ".." in relative.parts:
            return "<abs-path>"
        return (
            (marker + "/" if marker else "") + relative.as_posix()
            if relative.parts
            else marker or "."
        )
    normalized = _normalize_slashes(path_text)
    match = GENERIC_USER_HOME_PATTERN.match(normalized)
    if match:
        rest = match.group("rest").lstrip("/")
        return f"<user-home>/{rest}" if rest else "<user-home>"
    if normalized.startswith(("/home/", "/Users/")):
        parts = normalized.split("/", 3)
        return "<user-home>" + ("/" + parts[3] if len(parts) > 3 else "")
    return candidate.name or "<abs-path>"


def mask_share_safe_text(text: str, *, project_root: Path | None = None) -> str:
    if not text:
        return text

    def replace_url(match: re.Match[str]) -> str:
        scheme = match.group("scheme")
        port = match.group("port") or ""
        return f"{scheme}<local-host>{port}"

    def replace_host(match: re.Match[str]) -> str:
        port = match.group("port") or ""
        return f"<local-host>{port}"

    def replace_path(match: re.Match[str]) -> str:
        return _sanitize_path(match.group("path"), project_root=project_root)

    def replace_user_assignment(match: re.Match[str]) -> str:
        value = match.group("value")
        if value.casefold() not in _known_usernames():
            return match.group(0)
        return f"{match.group('prefix')}<user-name>{match.group('suffix')}"

    masked = SECRET_IN_TEXT.sub(lambda m: m[1] + "<redacted>", text)
    masked = LOCAL_HOST_URL_PATTERN.sub(replace_url, masked)
    masked = REMOTE_URL.sub("<remote-url>", masked)
    masked = re.sub(r"(<local-host>(?::[0-9]+)?)(?:[/?#][^\s<>]*)", r"\1", masked)
    masked = QUOTED_PATH.sub(
        lambda m: m["quote"] + replace_path(m) + m["quote"], masked
    )
    masked = LOCAL_HOST_PATTERN.sub(replace_host, masked)
    masked = WINDOWS_PATH_PATTERN.sub(replace_path, masked)
    masked = POSIX_PATH_PATTERN.sub(replace_path, masked)
    masked = USER_ASSIGNMENT_PATTERN.sub(replace_user_assignment, masked)
    return _mask_known_usernames(masked)


def sanitize_for_sharing(
    value: Any,
    *,
    project_root: Path | None = None,
    mask_text_fields: bool = True,
    current_key: str = "",
) -> Any:
    if mask_text_fields and current_key == "audio_profiles":
        return "<redacted>"
    if PRIVATE_FIELD.search(current_key):
        return "<redacted>"
    if isinstance(value, dict):
        return {
            key: sanitize_for_sharing(
                item,
                project_root=project_root,
                mask_text_fields=mask_text_fields,
                current_key=str(key),
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [
            sanitize_for_sharing(
                item,
                project_root=project_root,
                mask_text_fields=mask_text_fields,
                current_key=current_key,
            )
            for item in value
        ]
    if isinstance(value, str):
        if mask_text_fields and current_key.lower() in TEXT_KEYS_TO_MASK:
            return _masked_text(value)
        return mask_share_safe_text(value, project_root=project_root)
    return value


def render_share_safe_text(text: str, *, project_root: Path | None = None) -> str:
    stripped = text.lstrip()
    if stripped.startswith(("{", "[")):
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return mask_share_safe_text(text, project_root=project_root)
        return json.dumps(
            sanitize_for_sharing(payload, project_root=project_root),
            ensure_ascii=False,
            indent=2,
        )
    return mask_share_safe_text(text, project_root=project_root)


def write_share_safe_json(
    payload: Any,
    output_path: Path,
    *,
    project_root: Path | None = None,
    mask_text_fields: bool = True,
) -> Path:
    sanitized = sanitize_for_sharing(
        payload,
        project_root=project_root,
        mask_text_fields=mask_text_fields,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(sanitized, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return output_path


def export_share_safe_file(
    input_path: Path,
    output_path: Path | None = None,
    *,
    project_root: Path | None = None,
    mask_text_fields: bool = True,
) -> Path:
    destination = output_path or input_path.with_name(
        f"{input_path.stem}.share-safe{input_path.suffix}"
    )
    if input_path.resolve() == destination.resolve():
        raise ValueError("원본과 다른 출력 파일을 선택하세요.")
    original = input_path.read_text(encoding="utf-8-sig")
    stripped = original.lstrip()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if (
        input_path.suffix.lower() == ".log"
        and input_path.name == "codex_dictation.log"
        and mask_text_fields
    ):
        # Historical app logs may include arbitrary dictation and prompt text.
        rendered = f"로그 {len(original.splitlines())}줄 · 원문 비공개\n"
    elif input_path.suffix.lower() == ".jsonl":
        records = []
        for line in original.splitlines():
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                record = None
            # Corrupt or truncated entries must not be copied as plain text.
            cleaned = (
                sanitize_for_sharing(
                    record, project_root=project_root, mask_text_fields=mask_text_fields
                )
                if isinstance(record, dict)
                else {"omitted": "invalid record"}
            )
            records.append(json.dumps(cleaned, ensure_ascii=False))
        rendered = "".join(line + "\n" for line in records)
    elif input_path.suffix.lower() == ".json" or stripped.startswith(("{", "[")):
        try:
            payload = json.loads(original)
        except json.JSONDecodeError as exc:
            if input_path.suffix.lower() == ".json" or mask_text_fields:
                raise ValueError(
                    "JSON 문서를 해석하지 못해 내보내지 않았습니다."
                ) from exc
            rendered = mask_share_safe_text(original, project_root=project_root)
        else:
            rendered = json.dumps(
                sanitize_for_sharing(
                    payload,
                    project_root=project_root,
                    mask_text_fields=mask_text_fields,
                ),
                ensure_ascii=False,
                indent=2,
            )
    else:
        rendered = mask_share_safe_text(original, project_root=project_root)
    with destination.open("x", encoding="utf-8") as handle:
        handle.write(rendered)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(
        description="로그/결과물을 공유용으로 마스킹합니다."
    )
    parser.add_argument("--input", type=Path, required=True, help="원본 파일 경로")
    parser.add_argument("--output", type=Path, help="출력 파일 경로")
    parser.add_argument(
        "--mask-text",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="본문과 프롬프트 마스킹 (기본 켜짐)",
    )
    args = parser.parse_args()

    output = export_share_safe_file(
        args.input,
        args.output,
        project_root=PROJECT_ROOT,
        mask_text_fields=args.mask_text,
    )
    print(output.as_posix())


if __name__ == "__main__":
    main()
