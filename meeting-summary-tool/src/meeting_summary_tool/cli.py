"""CLI entrypoint for the meeting summary tool."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from meeting_summary_tool.io.audio_loader import resolve_audio_path
from meeting_summary_tool.models import AudioInput
from meeting_summary_tool.pipeline import (
    PipelineExecutionError,
    prepare_pipeline_run,
    run_pipeline,
)


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""

    parser = argparse.ArgumentParser(
        prog="meeting-summary-tool",
        description="회의첩 · 로컬 회의록과 할 일",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--serve", action="store_true", help="이 PC에서 회의첩 웹 화면 열기"
    )
    parser.add_argument("--workspace", type=Path, help="웹 데이터 저장 폴더")
    parser.add_argument("--port", type=int, default=0, help="로컬 포트 (기본 자동)")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--offline", action="store_true", help="이미 설치한 모델만 사용"
    )
    parser.add_argument(
        "--whisper-model", default="small", help="Whisper 모델명 또는 폴더"
    )
    parser.add_argument("--language", choices=["ko", "en", "auto"], default="ko")
    parser.add_argument(
        "--json", action="store_true", help="CLI에서 복원용 JSON도 저장"
    )
    mode.add_argument(
        "--input",
        help="음성, 영상 또는 TXT, MD, SRT, VTT, Voicepad JSON",
    )
    parser.add_argument(
        "--title",
        help="회의 제목",
    )
    parser.add_argument(
        "--date",
        help="회의 날짜 (예: 2026-04-11)",
    )
    parser.add_argument(
        "--attendees",
        help="쉼표로 구분한 참석자 목록",
    )
    parser.add_argument(
        "--notes",
        help="추가 메모",
    )
    parser.add_argument(
        "--output-dir",
        help="결과 저장 디렉토리",
    )
    parser.add_argument(
        "--summary-provider",
        default="local",
        choices=["local", "ollama", "mock"],
        help="요약 백엔드 선택",
    )
    parser.add_argument(
        "--summary-model",
        help="요약 모델 이름",
    )
    return parser


def parse_attendees(raw_attendees: str | None) -> list[str]:
    """Parse a comma-separated attendee list."""

    if not raw_attendees:
        return []
    return [item.strip() for item in raw_attendees.split(",") if item.strip()]


def build_audio_input_from_args(args: argparse.Namespace) -> AudioInput:
    """Convert CLI arguments into the shared audio input model."""

    audio_path = resolve_audio_path(args.input)
    if not audio_path.exists():
        raise FileNotFoundError(f"입력 파일을 찾을 수 없습니다: {audio_path}")
    if not audio_path.is_file():
        raise ValueError(f"입력 경로가 파일이 아닙니다: {audio_path}")

    output_dir = None
    if args.output_dir:
        output_dir = Path(args.output_dir).expanduser().resolve()

    return AudioInput(
        audio_path=audio_path,
        meeting_title=args.title,
        meeting_date=args.date,
        attendees=parse_attendees(args.attendees),
        notes=args.notes,
        output_dir=output_dir,
    )


def _render_run_summary(audio_input: AudioInput) -> list[str]:
    """Build a user-facing summary for the prepared run."""

    lines = [
        "meeting-summary-tool CLI 입력이 준비되었습니다.",
        f"- 입력 파일: {audio_input.audio_path}",
    ]
    if audio_input.meeting_title:
        lines.append(f"- 회의 제목: {audio_input.meeting_title}")
    if audio_input.meeting_date:
        lines.append(f"- 회의 날짜: {audio_input.meeting_date}")
    if audio_input.attendees:
        lines.append(f"- 참석자: {', '.join(audio_input.attendees)}")
    if audio_input.output_dir:
        lines.append(f"- 출력 디렉토리: {audio_input.output_dir}")
    return lines


def _render_result_summary(
    markdown_paths: list[Path], warnings: list[str]
) -> list[str]:
    """Build a user-facing result summary."""

    lines = ["meeting-summary-tool 파이프라인 실행이 완료되었습니다."]
    if markdown_paths:
        lines.append("- 생성 파일:")
        for path in markdown_paths:
            lines.append(f"  - {path}")
    if warnings:
        lines.append("- 경고:")
        for warning in warnings:
            lines.append(f"  - {warning}")
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI entrypoint."""

    # 일부 Windows 콘솔이 CP1252로 연결되어도 한국어 메시지에서 중단하지 않는다.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and getattr(stream, "encoding", None) not in (
            "utf-8",
            "UTF-8",
        ):
            stream.reconfigure(encoding="utf-8", errors="replace")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
    if args.summary_provider == "ollama" and not args.summary_model:
        parser.error("--summary-model로 로컬 Ollama 모델명을 지정하세요.")
    if args.serve:
        if not 0 <= args.port <= 65535:
            parser.error("포트는 0에서 65535 사이여야 합니다.")
        if args.summary_provider == "mock":
            parser.error("테스트 전용 mock은 웹에서 사용할 수 없습니다.")
        from .server import serve

        return serve(args)
    try:
        audio_input = build_audio_input_from_args(args)
    except (FileNotFoundError, ValueError) as exc:
        parser.exit(status=2, message=f"{exc}\n")

    prepared_run = prepare_pipeline_run(audio_input)

    for line in _render_run_summary(prepared_run.audio_input):
        print(line)
    print(f"- 정규화된 출력 디렉토리: {prepared_run.output_dir}")

    try:
        result = run_pipeline(
            prepared_run,
            model_provider=args.summary_provider,
            model_name=args.summary_model,
            language=args.language,
            offline=args.offline,
            whisper_model=args.whisper_model,
            save_json=args.json,
        )
    except PipelineExecutionError as exc:
        parser.exit(status=1, message=f"파이프라인 실행 실패: {exc}\n")

    markdown_paths = [artifact.path for artifact in result.artifacts]
    for line in _render_result_summary(markdown_paths, result.warnings):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
