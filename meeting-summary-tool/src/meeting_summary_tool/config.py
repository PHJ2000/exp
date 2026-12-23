"""Configuration helpers for local execution."""

from __future__ import annotations

from pathlib import Path


def resolve_default_output_dir() -> Path:
    """Return the default output directory for generated artifacts."""

    return Path.home() / "MeetingBook" / "exports"
