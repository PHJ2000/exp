"""Atomic UTF-8 files, shared by desktop settings, history and subtitle exports."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def write_text(path: Path, content: str, *, overwrite: bool = False) -> None:
    # Keep the temporary file on the same volume. Never follow a destination symlink.
    if path.is_symlink() or (not overwrite and path.exists()):
        raise FileExistsError(
            f"이미 존재하는 파일입니다. 다른 이름을 선택하세요. ({path.name})"
        )
    fd, name = tempfile.mkstemp(prefix=".voicepad-", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        if overwrite or os.name == "nt":
            (os.replace if overwrite else os.rename)(tmp, path)
        else:
            # If a second writer won the race this fails without replacing its file.
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
