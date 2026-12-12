"""의존성 없는 .pyz와 선택적 Windows 단일 파일을 만든다."""

import argparse
import shutil
import subprocess
import sys
import tempfile
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "dist"
SRC = ROOT / "src" / "meeting_summary_tool"


def package():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--windows",
        action="store_true",
        help="Windows에서 PyInstaller로 음성 기능도 포함",
    )
    args = parser.parse_args()
    TARGET.mkdir(exist_ok=True)
    if args.windows:
        if sys.platform != "win32":
            parser.error("Windows용 Python이 필요합니다.")
        subprocess.run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--onefile",
                "--clean",
                "--noconfirm",
                "--name",
                "MeetingBook",
                "--paths",
                str(SRC.parent),
                "--distpath",
                str(TARGET),
                "--workpath",
                str(ROOT / "build"),
                "--specpath",
                str(ROOT / "build"),
                "--add-data",
                f"{SRC / 'web'};meeting_summary_tool/web",
                "--collect-data",
                "faster_whisper",
                "--collect-binaries",
                "ctranslate2",
                "--collect-binaries",
                "onnxruntime",
                "--exclude-module",
                "torch",
                "--exclude-module",
                "transformers",
                str(ROOT / "scripts" / "launch.py"),
            ],
            check=True,
            cwd=ROOT,
        )
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "release_notices.py"),
                str(TARGET / "notices"),
            ],
            check=True,
            cwd=ROOT,
        )
        return
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for path in SRC.rglob("*"):
            if not path.is_file() or path.suffix not in (
                ".py",
                ".js",
                ".html",
                ".svg",
                ".css",
            ):
                continue
            target = folder / path.relative_to(SRC.parent)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        shutil.copyfile(ROOT / "scripts" / "launch.py", folder / "__main__.py")
        target = TARGET / "meeting-book.pyz"
        zipapp.create_archive(
            folder, target, interpreter="/usr/bin/env python3", compressed=True
        )
        print(f"회의첩 파일을 만들었습니다. {target.name}")


if __name__ == "__main__":
    package()
